"""Read-only HAPI availability check for the FHIR Claims Intelligence project.

Run with the project's activated Python interpreter. Only GET /metadata is used.
No patient requests, credential displays, raw responses, logs or project writes.
"""
import sys
import time

URL = "https://hapi.fhir.org/baseR4/metadata"
REQUIRED = {"Patient", "ExplanationOfBenefit", "Claim", "Coverage", "Encounter"}


def check(requests, get):
    try:
        with get(URL, headers={"Accept": "application/fhir+json"}, timeout=(8, 45),
                 allow_redirects=False, stream=True) as response:
            status = response.status_code
            if status != 200:
                if status == 429:
                    return "RATE_LIMITED", "Wait before retrying. HAPI returned HTTP 429."
                if 500 <= status <= 599:
                    return "SERVER_OR_GATEWAY", f"HTTP {status}. Retry later."
                return "HTTP_ERROR", f"HTTP {status}. Check whether this network permits the public endpoint."
            try:
                doc = response.json()
            except ValueError:
                return "NOT_JSON", "HTTP 200 did not contain FHIR JSON. Check for a network sign-in page."
    except requests.exceptions.ProxyError:
        return "PROXY_ERROR", "Check the approved proxy configuration on this device."
    except requests.exceptions.SSLError:
        return "TLS_ERROR", "Check the system clock and trusted certificates. Keep certificate checks enabled."
    except requests.exceptions.ConnectTimeout:
        return "CONNECT_TIMEOUT", "The HTTPS connection took too long. Try again later."
    except requests.exceptions.Timeout:
        return "READ_TIMEOUT", "No timely response from HAPI or the network gateway. Try later."
    except requests.exceptions.ConnectionError as exc:
        # Classify the nested Requests/urllib3 reason locally. Never print the exception or proxy URL.
        reason = str(exc).lower()
        if any(s in reason for s in ("getaddrinfo", "name resolution", "failed to resolve", "11001")):
            return "DNS_ERROR", "The network could not resolve a required host. Check DNS or your configured proxy."
        if "timed out" in reason or "timeout" in reason:
            return "TIMEOUT", "No timely reply. Retry the metadata check later."
        if "refused" in reason:
            return "REFUSED", "A connection was refused. Confirm that HTTPS to HAPI is permitted."
        if "reset" in reason or "closed connection" in reason:
            return "RESET", "The connection closed before completing. Retry later on an approved network."
        return "CONNECTION_ERROR", "Check HAPI availability and your approved network connection."
    except (requests.RequestException, OSError):
        return "REQUEST_ERROR", "Check local network and certificate configuration."
    if not isinstance(doc, dict) or doc.get("resourceType") != "CapabilityStatement" or doc.get("fhirVersion") != "4.0.1":
        return "UNEXPECTED_METADATA", "Expected a FHIR R4 4.0.1 CapabilityStatement."
    try:
        resources = {r["type"]: r for api in doc["rest"] if api.get("mode") == "server"
                     for r in api.get("resource", [])}
        for name in sorted(REQUIRED):
            if not any(i["code"] == "search-type" for i in resources.get(name, {}).get("interaction", [])):
                return "MISSING_SEARCH", f"Metadata does not advertise search for {name}."
        includes = set(resources["ExplanationOfBenefit"].get("searchInclude", []))
        if "*" not in includes and not all("ExplanationOfBenefit:" + k in includes
                                          for k in ("patient", "provider", "claim", "coverage", "encounter")):
            return "MISSING_INCLUDE", "The exploration script requires additional EOB search includes."
    except (AttributeError, KeyError, TypeError):
        return "INVALID_METADATA", "The capability statement has an unexpected structure."
    return "PASS", "HTTP 200. HAPI advertises R4 and the five required searches. The data scan still needs to run."


def main():
    try:
        import requests
    except ImportError:
        print("Result = NO_REQUESTS. Activate the project virtual environment first.")
        return 2
    print("Testing HAPI metadata only. Allow about 55 seconds.", flush=True)
    begin = time.monotonic()
    status, note = check(requests, requests.get)
    print("Result =", status)
    print(note)
    print("Elapsed =", round(time.monotonic() - begin, 1), "seconds")
    if status != "PASS":
        print("The packaged evidence and dashboard work independently of HAPI.")
    return 0 if status == "PASS" else 1


if __name__ == "__main__":
    sys.exit(main())
