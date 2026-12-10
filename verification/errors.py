"""Defines framework-independent exceptions for invalid input, missing
domain objects and conflicting review operations.

Allows application adapters to translate domain failures into appropriate
HTTP responses without coupling business logic to Django Ninja.
"""

# error handling rather than generic Value error
class ReviewError(ValueError):
    """Base exception for review-layer domain errors."""

class InvalidInput(ReviewError): # mapped to HTTP 400
    pass

class NotFound(ReviewError): # mapped to HTTP 404
    pass
 
class Conflict(ReviewError): # mapped to HTTP 409
    pass