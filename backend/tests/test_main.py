"""
Tests for Main Application

Tests the basic application setup, health check, and configuration.
"""

import pytest
from fastapi import status


def test_root_endpoint(client):
    """
    Test the root endpoint returns API information.
    
    Expected:
    - Status code 200
    - Response contains API name and version
    """
    response = client.get("/")
    
    assert response.status_code == status.HTTP_200_OK
    
    data = response.json()
    assert "name" in data
    assert "version" in data
    assert "status" in data
    assert data["status"] == "running"


def test_health_check_endpoint(client):
    """
    Test the health check endpoint.
    
    Expected:
    - Status code 200 (or 503 if DB unavailable)
    - Response contains health status
    """
    response = client.get("/api/v1/health")
    
    # Accept either 200 (healthy) or 503 (unhealthy)
    assert response.status_code in [
        status.HTTP_200_OK,
        status.HTTP_503_SERVICE_UNAVAILABLE
    ]
    
    data = response.json()
    assert "status" in data
    assert "application" in data
    assert "database" in data
    assert data["application"] == "running"


def test_docs_accessible(client):
    """
    Test that API documentation is accessible.
    
    Expected:
    - Swagger UI returns 200
    """
    response = client.get("/api/v1/docs")
    assert response.status_code == status.HTTP_200_OK


def test_openapi_schema_accessible(client):
    """
    Test that OpenAPI schema is accessible.
    
    Expected:
    - OpenAPI JSON returns 200
    - Response is valid JSON
    """
    response = client.get("/api/v1/openapi.json")
    assert response.status_code == status.HTTP_200_OK
    
    schema = response.json()
    assert "openapi" in schema
    assert "info" in schema
    assert "paths" in schema


# Interview Explanation:
# ---------------------
# 
# What Are We Testing?
# 
# 1. Application Startup:
#    - API starts successfully
#    - Configuration loaded correctly
#    - Basic endpoints respond
# 
# 2. Health Check:
#    - Critical for production monitoring
#    - Load balancers use this
#    - Database connection verified
# 
# 3. Documentation:
#    - Swagger UI accessible
#    - OpenAPI schema valid
#    - Important for frontend team
# 
# 4. Test Structure:
#    def test_function_name(client):
#        # Arrange: Set up test data
#        # Act: Perform action (make request)
#        response = client.get("/endpoint")
#        # Assert: Verify results
#        assert response.status_code == 200
# 
# 5. Why These Tests?
#    - Catch configuration errors
#    - Verify deployment worked
#    - Ensure basic functionality
#    - Foundation for more tests
