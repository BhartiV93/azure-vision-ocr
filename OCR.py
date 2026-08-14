import argparse
import os
import sys
import time
from urllib.parse import urlparse

import requests
from dotenv import load_dotenv


API_VERSION = "v3.2"
HTTP_TIMEOUT_SECONDS = 15
DEFAULT_OCR_TIMEOUT_SECONDS = 30
POLLING_INTERVAL_SECONDS = 1


class OCRPipelineError(Exception):
    """Represent an expected error in the OCR pipeline."""


def validate_image_url(image_url):
    """Check whether the input has a basic HTTP or HTTPS URL structure."""

    try:
        parsed_url = urlparse(image_url)
    except ValueError as error:
        raise OCRPipelineError(
            "The supplied image URL is invalid."
        ) from error

    if parsed_url.scheme not in ("http", "https"):
        raise OCRPipelineError(
            "The image URL must begin with http:// or https://."
        )

    if not parsed_url.netloc:
        raise OCRPipelineError(
            "The image URL must include a valid domain name."
        )


def load_azure_configuration():
    """Load the Azure endpoint and API key from environment variables."""

    load_dotenv()

    endpoint = os.getenv("AZURE_VISION_ENDPOINT")
    api_key = os.getenv("AZURE_VISION_KEY")

    if not endpoint:
        raise OCRPipelineError(
            "AZURE_VISION_ENDPOINT is missing from the .env file."
        )

    if not api_key:
        raise OCRPipelineError(
            "AZURE_VISION_KEY is missing from the .env file."
        )

    return endpoint.rstrip("/"), api_key


def get_response_json(response, context):
    """Convert an HTTP response to JSON or raise a helpful error."""

    try:
        return response.json()
    except requests.exceptions.JSONDecodeError as error:
        raise OCRPipelineError(
            f"Azure returned an invalid JSON response while {context}."
        ) from error


def get_azure_error_message(response):
    """Extract an informative message from an Azure error response."""

    try:
        response_body = response.json()
    except requests.exceptions.JSONDecodeError:
        return response.text.strip() or "No error details were returned."

    azure_error = response_body.get("error", {})

    if isinstance(azure_error, dict):
        return azure_error.get("message", str(response_body))

    return str(response_body)


def submit_read_request(image_url, endpoint, api_key):
    """Submit a remote image to the Azure AI Vision Read API."""

    submit_url = (
        f"{endpoint}/vision/{API_VERSION}/read/analyze"
    )

    headers = {
        "Ocp-Apim-Subscription-Key": api_key,
        "Content-Type": "application/json"
    }

    request_body = {
        "url": image_url
    }

    try:
        response = requests.post(
            submit_url,
            headers=headers,
            json=request_body,
            timeout=HTTP_TIMEOUT_SECONDS
        )

    except requests.exceptions.Timeout as error:
        raise OCRPipelineError(
            "The request timed out while submitting the image."
        ) from error

    except requests.exceptions.ConnectionError as error:
        raise OCRPipelineError(
            "Could not connect to Azure. Check your internet "
            "connection and endpoint."
        ) from error

    except requests.exceptions.RequestException as error:
        raise OCRPipelineError(
            f"An unexpected request error occurred: {error}"
        ) from error

    if response.status_code == 401:
        raise OCRPipelineError(
            "Authentication failed. Check your Azure Vision API key."
        )

    if response.status_code == 403:
        raise OCRPipelineError(
            "Access was forbidden. Check the API key, endpoint "
            "and resource permissions."
        )

    if response.status_code == 429:
        raise OCRPipelineError(
            "Azure's request limit has been reached. "
            "Wait before trying again."
        )

    if response.status_code != 202:
        error_message = get_azure_error_message(response)

        raise OCRPipelineError(
            f"Azure rejected the request. "
            f"HTTP {response.status_code}: {error_message}"
        )

    operation_location = response.headers.get("Operation-Location")

    if not operation_location:
        raise OCRPipelineError(
            "Azure accepted the request but did not return "
            "an Operation-Location header."
        )

    return operation_location


def poll_read_result(
    operation_location,
    api_key,
    timeout_seconds=DEFAULT_OCR_TIMEOUT_SECONDS,
    polling_interval=POLLING_INTERVAL_SECONDS
):
    """Poll Azure until OCR processing succeeds, fails or times out."""

    headers = {
        "Ocp-Apim-Subscription-Key": api_key
    }

    deadline = time.monotonic() + timeout_seconds

    while time.monotonic() < deadline:
        try:
            response = requests.get(
                operation_location,
                headers=headers,
                timeout=HTTP_TIMEOUT_SECONDS
            )

        except requests.exceptions.Timeout as error:
            raise OCRPipelineError(
                "The request timed out while retrieving the OCR result."
            ) from error

        except requests.exceptions.ConnectionError as error:
            raise OCRPipelineError(
                "Could not connect to Azure while retrieving "
                "the OCR result."
            ) from error

        except requests.exceptions.RequestException as error:
            raise OCRPipelineError(
                f"An unexpected polling error occurred: {error}"
            ) from error

        if response.status_code == 401:
            raise OCRPipelineError(
                "Authentication failed while retrieving the OCR result."
            )

        if response.status_code == 403:
            raise OCRPipelineError(
                "Access was forbidden while retrieving the OCR result."
            )

        if response.status_code == 429:
            raise OCRPipelineError(
                "Azure's request limit was reached while polling. "
                "Wait before trying again."
            )

        if response.status_code != 200:
            error_message = get_azure_error_message(response)

            raise OCRPipelineError(
                f"Could not retrieve the OCR result. "
                f"HTTP {response.status_code}: {error_message}"
            )

        result = get_response_json(
            response,
            context="retrieving the OCR result"
        )

        status = result.get("status", "").lower()

        print(f"OCR status: {status or 'unknown'}")

        if status == "succeeded":
            return result

        if status == "failed":
            azure_error = result.get("error", {})

            if isinstance(azure_error, dict):
                error_message = azure_error.get(
                    "message",
                    "Azure was unable to process the supplied image."
                )
            else:
                error_message = str(azure_error)

            raise OCRPipelineError(
                f"OCR processing failed: {error_message}"
            )

        if status not in ("notstarted", "running"):
            raise OCRPipelineError(
                f"Azure returned an unexpected status: "
                f"{status or 'missing'}."
            )

        time.sleep(polling_interval)

    raise OCRPipelineError(
        f"OCR processing did not complete within "
        f"{timeout_seconds} seconds."
    )


def extract_text(result):
    """Extract recognized text into a page-and-line structure."""

    analyze_result = result.get("analyzeResult", {})
    read_results = analyze_result.get("readResults", [])

    pages = []

    for page_result in read_results:
        page_number = page_result.get("page", len(pages) + 1)
        extracted_lines = []

        for line_result in page_result.get("lines", []):
            line_text = line_result.get("text", "").strip()

            if line_text:
                extracted_lines.append(line_text)

        if extracted_lines:
            pages.append(
                {
                    "page": page_number,
                    "lines": extracted_lines
                }
            )

    return pages


def print_structured_text(pages):
    """Print recognized text by page and line."""

    if not pages:
        print("No text was found in the supplied image.")
        return

    print("\nRecognized text")
    print("----------------")

    for page in pages:
        print(f"\nPage {page['page']}:")

        for line_number, line_text in enumerate(
            page["lines"],
            start=1
        ):
            print(f"  {line_number:02d}: {line_text}")


def parse_arguments():
    """Read command-line arguments."""

    parser = argparse.ArgumentParser(
        description=(
            "Extract text from a remote image using "
            "Azure AI Vision's asynchronous Read API."
        )
    )

    parser.add_argument(
        "image_url",
        help="Public URL of the image to analyse."
    )

    parser.add_argument(
        "--timeout",
        type=int,
        default=DEFAULT_OCR_TIMEOUT_SECONDS,
        help=(
            "Maximum time to wait for OCR processing, "
            f"in seconds. Default: {DEFAULT_OCR_TIMEOUT_SECONDS}."
        )
    )

    return parser.parse_args()


def main():
    """Run the command-line OCR application."""

    arguments = parse_arguments()

    try:
        if arguments.timeout <= 0:
            raise OCRPipelineError(
                "The timeout must be greater than zero seconds."
            )

        validate_image_url(arguments.image_url)
        endpoint, api_key = load_azure_configuration()

        print("Submitting image to Azure AI Vision...")

        operation_location = submit_read_request(
            image_url=arguments.image_url,
            endpoint=endpoint,
            api_key=api_key
        )

        print("Image accepted by Azure.")
        print("Waiting for OCR processing to complete...")

        result = poll_read_result(
            operation_location=operation_location,
            api_key=api_key,
            timeout_seconds=arguments.timeout
        )

        print("OCR processing completed successfully.")

        pages = extract_text(result)
        print_structured_text(pages)

    except OCRPipelineError as error:
        print(f"Error: {error}", file=sys.stderr)
        sys.exit(1)

    except KeyboardInterrupt:
        print(
            "\nOCR operation cancelled by the user.",
            file=sys.stderr
        )
        sys.exit(130)


if __name__ == "__main__":
    main()