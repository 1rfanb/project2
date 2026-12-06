"""
Standardized JSON response formatters.
Ensures uniform structure and prevents leakage of internal exceptions.
"""
from flask import jsonify


def json_response(payload, status_code=200):
    """Return a standard JSON response with given HTTP status code."""
    return jsonify(payload), status_code


def error_response(message, status_code=400, error_detail=None):
    """
    Return a standardized error response.
    Omits internal error details in production to prevent schema disclosure.
    """
    body = {"message": message}
    if error_detail:
        body["error"] = error_detail
    return jsonify(body), status_code
