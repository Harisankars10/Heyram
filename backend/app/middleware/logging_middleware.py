"""
Request Logging Middleware

Logs all incoming requests and outgoing responses for monitoring and debugging.
"""

import time
import logging
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import Response

# Configure logger
logger = logging.getLogger(__name__)


class LoggingMiddleware(BaseHTTPMiddleware):
    """
    Middleware to log all HTTP requests and responses.
    
    Logs:
    - Request method and path
    - Request processing time
    - Response status code
    - Client IP address
    """
    
    async def dispatch(self, request: Request, call_next) -> Response:
        """
        Process the request and log details.
        
        Args:
            request: Incoming HTTP request
            call_next: Next middleware or route handler
            
        Returns:
            Response: HTTP response
        """
        # Record start time
        start_time = time.time()
        
        # Get client IP
        client_ip = request.client.host if request.client else "unknown"
        
        # Log incoming request
        logger.info(
            f"Incoming request: {request.method} {request.url.path} from {client_ip}"
        )
        
        # Process request
        try:
            response = await call_next(request)
            
            # Calculate processing time
            process_time = time.time() - start_time
            
            # Log response
            logger.info(
                f"Completed: {request.method} {request.url.path} "
                f"Status: {response.status_code} "
                f"Time: {process_time:.3f}s"
            )
            
            # Add custom header with processing time
            response.headers["X-Process-Time"] = str(process_time)
            
            return response
            
        except Exception as e:
            # Log error
            process_time = time.time() - start_time
            logger.error(
                f"Error processing request: {request.method} {request.url.path} "
                f"Error: {str(e)} "
                f"Time: {process_time:.3f}s"
            )
            raise


# Interview Explanation:
# ---------------------
# 
# Middleware in FastAPI:
# 
# 1. What is Middleware?
#    - Code that runs for EVERY request
#    - Runs before route handler
#    - Can modify request/response
#    - Useful for logging, authentication, CORS
# 
# 2. Request Flow:
#    Client → Middleware → Route Handler → Middleware → Client
#           (before)                        (after)
# 
# 3. Use Cases:
#    - Logging (what we implement here)
#    - Authentication
#    - Rate limiting
#    - CORS headers
#    - Request ID generation
# 
# 4. Benefits:
#    - Centralized logging
#    - Automatic for all endpoints
#    - Performance monitoring
#    - Debugging assistance
# 
# 5. What We Log:
#    - Request method (GET, POST, etc.)
#    - Request path (/api/v1/vehicles)
#    - Client IP address
#    - Response status code (200, 404, 500, etc.)
#    - Processing time (in seconds)
# 
# 6. X-Process-Time Header:
#    - Custom header added to response
#    - Frontend can see how long request took
#    - Useful for performance optimization
