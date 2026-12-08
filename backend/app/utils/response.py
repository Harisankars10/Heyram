"""
Standard API Response Utilities

Provides consistent response formatting across all API endpoints.
"""

from typing import Any, Optional, List
from fastapi.responses import JSONResponse


def success_response(
    data: Any = None,
    message: str = "Success",
    status_code: int = 200
) -> JSONResponse:
    """
    Create a standard success response.
    
    Args:
        data: Response data (can be dict, list, or any serializable object)
        message: Success message
        status_code: HTTP status code (default: 200)
        
    Returns:
        JSONResponse with standard format
        
    Example:
        >>> return success_response(
        ...     data={"user_id": 123, "name": "John"},
        ...     message="User retrieved successfully"
        ... )
        {
            "success": true,
            "data": {"user_id": 123, "name": "John"},
            "message": "User retrieved successfully",
            "errors": []
        }
    """
    return JSONResponse(
        status_code=status_code,
        content={
            "success": True,
            "data": data,
            "message": message,
            "errors": []
        }
    )


def error_response(
    message: str,
    errors: Optional[List[str]] = None,
    status_code: int = 400
) -> JSONResponse:
    """
    Create a standard error response.
    
    Args:
        message: Error message
        errors: List of detailed error messages (optional)
        status_code: HTTP status code (default: 400)
        
    Returns:
        JSONResponse with standard error format
        
    Example:
        >>> return error_response(
        ...     message="Validation failed",
        ...     errors=["Email is required", "Password too short"],
        ...     status_code=422
        ... )
        {
            "success": false,
            "data": null,
            "message": "Validation failed",
            "errors": ["Email is required", "Password too short"]
        }
    """
    return JSONResponse(
        status_code=status_code,
        content={
            "success": False,
            "data": None,
            "message": message,
            "errors": errors or []
        }
    )


def paginated_response(
    data: List[Any],
    page: int,
    page_size: int,
    total_count: int,
    message: str = "Data retrieved successfully"
) -> JSONResponse:
    """
    Create a paginated response with metadata.
    
    Args:
        data: List of items for current page
        page: Current page number (1-indexed)
        page_size: Number of items per page
        total_count: Total number of items across all pages
        message: Success message
        
    Returns:
        JSONResponse with pagination metadata
        
    Example:
        >>> return paginated_response(
        ...     data=[{"id": 1}, {"id": 2}],
        ...     page=1,
        ...     page_size=10,
        ...     total_count=25
        ... )
        {
            "success": true,
            "data": [{"id": 1}, {"id": 2}],
            "message": "Data retrieved successfully",
            "errors": [],
            "pagination": {
                "page": 1,
                "page_size": 10,
                "total_count": 25,
                "total_pages": 3,
                "has_next": true,
                "has_previous": false
            }
        }
    """
    total_pages = (total_count + page_size - 1) // page_size
    
    return JSONResponse(
        status_code=200,
        content={
            "success": True,
            "data": data,
            "message": message,
            "errors": [],
            "pagination": {
                "page": page,
                "page_size": page_size,
                "total_count": total_count,
                "total_pages": total_pages,
                "has_next": page < total_pages,
                "has_previous": page > 1
            }
        }
    )


# Interview Explanation:
# ---------------------
# 
# Why Consistent Response Format?
# 
# 1. Predictability:
#    - Frontend always knows response structure
#    - Easier error handling
#    - Consistent parsing logic
# 
# 2. Standard Format:
#    {
#      "success": true/false,    // Quick check if request succeeded
#      "data": {},               // Actual response data
#      "message": "...",         // Human-readable message
#      "errors": []              // List of errors if any
#    }
# 
# 3. Benefits:
#    - Frontend can check "success" field first
#    - "data" contains actual response (null on error)
#    - "errors" array for detailed validation errors
#    - Easy to add logging/monitoring
# 
# 4. Pagination:
#    - Includes metadata for pagination UI
#    - has_next/has_previous for navigation
#    - total_pages for page number display
# 
# 5. HTTP Status Codes:
#    - 200: Success
#    - 201: Created
#    - 400: Bad request (validation error)
#    - 401: Unauthorized (not logged in)
#    - 403: Forbidden (logged in but no access)
#    - 404: Not found
#    - 500: Server error
