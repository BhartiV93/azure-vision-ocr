# Azure AI Vision OCR Pipeline

A Python command-line application that extracts structured text from a remote image URL using the asynchronous Azure AI Vision Read API.

The application submits an image for analysis, polls Azure until processing completes, and displays the recognized text by page and line.

## Problem Statement

Organisations often store useful information inside screenshots, scanned documents, posters, notices and photographs. Although people can read this information, software initially sees the image only as pixels.

Optical Character Recognition (OCR) converts printed or handwritten text in an image into machine-readable text that can be searched, stored, analysed or passed to another application.

This project demonstrates how to build a small OCR pipeline using Python and the Azure AI Vision asynchronous Read API.

## Features

- Accepts a public image URL as command-line input
- Validates the basic URL structure
- Loads Azure credentials securely from environment variables
- Submits images to the Azure AI Vision Read API
- Retrieves the `Operation-Location` returned by Azure
- Polls until OCR processing succeeds or fails
- Extracts recognized text by page and line
- Supports a configurable overall timeout
- Handles common authentication, connection and API errors
- Reports when no readable text is found

## Solution Flow

```mermaid
flowchart TD
    A["User provides image URL"] --> B["Validate URL"]
    B --> C["Load Azure configuration"]
    C --> D["POST image URL to Read API"]
    D --> E["Receive Operation-Location"]
    E --> F["GET operation status"]
    F --> G{"Status"}
    G -->|"notStarted or running"| F
    G -->|"succeeded"| H["Extract and print text"]
    G -->|"failed or timeout"| I["Display error"]
```

## Why Is the Read API Asynchronous?

OCR processing time can vary depending on image size, quality, layout and the amount of text.

Instead of keeping the original request open until processing finishes, Azure:

1. Accepts the image for processing.
2. Returns HTTP `202 Accepted`.
3. Provides an `Operation-Location` header.
4. Allows the client to check the operation status.
5. Returns the OCR result when processing succeeds.

The repeated status check is called polling.

## Project Structure

```text
azure-vision-ocr/
├── .env.example
├── .gitignore
├── OCR.py
├── README.md
└── requirements.txt
```

The following local files and directories are excluded from GitHub:

```text
.env
.venv/
.vscode/
__pycache__/
```

## Prerequisites

Before running the project, you need:

- Python 3.10 or later
- An Azure subscription
- An Azure AI Vision resource
- A Vision API key and endpoint
- A publicly accessible image URL
- Git, if you want to clone or contribute to the repository

## Azure Resource Setup

1. Sign in to the [Azure portal](https://portal.azure.com/).
2. Create an Azure AI Vision or compatible Azure AI services resource.
3. Select an available region and pricing tier.
4. Open the deployed resource.
5. Navigate to **Keys and Endpoint**.
6. Copy the endpoint and one API key.

Do not add the real API key to source code or commit it to GitHub.

## Local Setup

### 1. Clone the repository

```powershell
git clone https://github.com/BhartiV93/azure-vision-ocr.git
cd azure-vision-ocr
```

Alternatively, download and open the project folder in VS Code.

### 2. Create a virtual environment

```powershell
python -m venv .venv
```

### 3. Activate the virtual environment

On Windows PowerShell:

```powershell
.\.venv\Scripts\Activate.ps1
```

On macOS or Linux:

```bash
source .venv/bin/activate
```

### 4. Install dependencies

```powershell
pip install -r requirements.txt
```

## Environment Configuration

Copy `.env.example` and rename the copy to `.env`.

Add your Azure configuration:

```dotenv
AZURE_VISION_ENDPOINT=https://your-resource-name.cognitiveservices.azure.com
AZURE_VISION_KEY=your-api-key
```

The `.env` file is excluded through `.gitignore` and must not be uploaded to GitHub.

## Running the Application

Run the script with a public image URL:

```powershell
python OCR.py "https://example.com/image-with-text.jpg"
```

Use the optional timeout argument to change the maximum OCR polling duration:

```powershell
python OCR.py "https://example.com/image-with-text.jpg" --timeout 60
```

The default overall timeout is 30 seconds.

## Example

```powershell
python OCR.py "https://i.ytimg.com/vi/lgX38fNbxmw/maxresdefault.jpg"
```

Example output:

```text
Submitting image to Azure AI Vision...
Image accepted by Azure.
Waiting for OCR processing to complete...
OCR status: succeeded
OCR processing completed successfully.

Recognized text
----------------

Page 1:
  01: Align Image & Text Aside
  02: Lorem ipsum, dolor sit amet consectetur adipiscing elit.
```

The exact output depends on the content and quality of the supplied image.

## Azure API Endpoints

This project uses version `v3.2` of the Azure AI Vision Read API.

### Submit an image

**HTTP method**

```http
POST
```

**Endpoint**

```text
{AZURE_VISION_ENDPOINT}/vision/v3.2/read/analyze
```

**Required headers**

```http
Ocp-Apim-Subscription-Key: {AZURE_VISION_KEY}
Content-Type: application/json
```

**Request body**

```json
{
  "url": "https://example.com/image-with-text.jpg"
}
```

**Successful response**

Azure returns:

```http
202 Accepted
```

The response includes:

```http
Operation-Location: {endpoint}/vision/v3.2/read/analyzeResults/{operationId}
```

The response indicates that Azure accepted the request. It does not mean the OCR operation has finished.

### Retrieve the result

**HTTP method**

```http
GET
```

**Endpoint**

The application uses the complete URL returned in the `Operation-Location` header:

```text
{endpoint}/vision/v3.2/read/analyzeResults/{operationId}
```

**Required header**

```http
Ocp-Apim-Subscription-Key: {AZURE_VISION_KEY}
```

**Example processing response**

```json
{
  "status": "running"
}
```

**Example successful response**

```json
{
  "status": "succeeded",
  "analyzeResult": {
    "readResults": [
      {
        "page": 1,
        "lines": [
          {
            "text": "Example recognized text"
          }
        ]
      }
    ]
  }
}
```

Recognized line text is extracted from:

```text
analyzeResult.readResults[].lines[].text
```

## Operation Statuses

| Status | Meaning | Application action |
|---|---|---|
| `notStarted` | Processing has not started | Wait and poll again |
| `running` | OCR processing is underway | Wait and poll again |
| `succeeded` | Processing completed | Extract and display text |
| `failed` | Processing failed | Display an error |

The application waits one second between polling attempts to avoid unnecessary requests.

## Error Handling

The application handles the following common scenarios:

| Scenario | Behaviour |
|---|---|
| Invalid URL structure | Displays a URL validation message |
| Missing endpoint or API key | Reports missing environment configuration |
| Incorrect API key | Reports an authentication error |
| Forbidden access | Reports a permission or configuration error |
| Rate limiting | Advises the user to wait before retrying |
| Network connection failure | Displays a connection error |
| Individual HTTP timeout | Stops the affected request |
| Overall OCR timeout | Stops the polling process |
| Failed OCR operation | Displays the Azure failure message |
| Missing `Operation-Location` | Reports an invalid submission response |
| Invalid JSON response | Reports an unexpected Azure response |
| No readable text | Displays a no-text-found message |
| Keyboard interruption | Cancels the application cleanly |

## HTTP Status Codes

| Code | Meaning |
|---|---|
| `200 OK` | The polling request succeeded |
| `202 Accepted` | Azure accepted the OCR submission |
| `400 Bad Request` | The request or image input was invalid |
| `401 Unauthorized` | The API key was missing or invalid |
| `403 Forbidden` | The application was not permitted to use the resource |
| `404 Not Found` | The endpoint or operation could not be found |
| `429 Too Many Requests` | The Azure request limit was exceeded |
| `500+` | Azure encountered a service-side error |

## Design Decisions

### Direct REST requests

The project uses the Python `requests` library rather than an Azure SDK. This makes the assessment’s asynchronous workflow explicit and demonstrates:

- Endpoint construction
- HTTP methods
- Authentication headers
- JSON request and response handling
- HTTP status codes
- `Operation-Location`
- Polling

### Environment variables

The endpoint and API key are loaded from `.env` rather than being hard-coded. This reduces the risk of exposing credentials in GitHub.

### Structured output

The response is simplified into pages and lines while preserving the main document structure. Azure also returns individual words, confidence values and bounding-box coordinates, but those details are outside this project’s core requirements.

### Separate timeout controls

The application uses:

- An HTTP timeout for individual requests
- An overall timeout for the complete polling operation

These protect the program from waiting indefinitely.

## Limitations

- Only remote image URLs are accepted.
- The image must be publicly accessible to Azure.
- Local file and PDF input are not exposed through the command line.
- Output is displayed in the terminal rather than saved to a file.
- Visual reading order may not always match the document’s logical structure.
- The application uses API-key authentication rather than managed identity.

## Potential Enhancements

Future versions could add:

- Local image and PDF uploads
- JSON or text-file output
- Word-level confidence scores
- Bounding-box visualisation
- Exponential backoff when polling
- Automatic retry for temporary service errors
- Automated unit tests with mocked HTTP responses
- Azure Key Vault integration
- Managed Identity authentication
- A Streamlit web interface
- Azure Blob Storage integration
- Comparison with Azure Document Intelligence

## Security Considerations

- Never commit `.env` to GitHub.
- Never include the API key in screenshots or recorded demonstrations.
- Use `.env.example` to document the required variables.
- Rotate the API key immediately if it is exposed.
- Use managed identity or a secure secret-management system for production deployments.
- Avoid processing sensitive images without appropriate privacy and governance controls.

## Dependencies

The project uses:

- `requests` for HTTP requests
- `python-dotenv` for loading environment variables

Install all tested dependencies with:

```powershell
pip install -r requirements.txt
```

## Reference

- [Microsoft: Call the Azure Vision v3.2 Read API](https://learn.microsoft.com/en-us/azure/ai-services/computer-vision/how-to/call-read-api)
- [Microsoft: Azure Vision OCR overview](https://learn.microsoft.com/en-us/azure/ai-services/computer-vision/overview-ocr)

## Author

Bharti Verma