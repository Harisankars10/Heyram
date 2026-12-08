# BACKEND IMPLEMENTATION PLAN
## Car Marketplace Platform - Complete Backend Development

**Document Version:** 1.0  
**Created:** December 8, 2026  
**Project Type:** Car Marketplace Backend (College Placement Project)  
**Technology Stack:** Python, FastAPI, PostgreSQL, SQLAlchemy, Alembic

---

## EXECUTIVE SUMMARY

This implementation plan outlines the complete backend architecture for a comprehensive car marketplace platform. The system enables sellers to list vehicles, buyers to search and purchase contact-access subscriptions, secure payment processing through Razorpay, AI-powered verification, and complete financial management including advance payments, monthly charges, and refund processing.

**Key Requirements:**
- NO Frontend Development (Backend Only)
- RESTful API design for future frontend integration
- Secure financial transaction management
- Role-based access control (Seller, Buyer, Admin)
- Payment gateway integration (Razorpay Test Mode)
- AI service integration interfaces
- Complete audit trail and notification system

---

## 1. ARCHITECTURE OVERVIEW

### 1.1 High-Level Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                   FUTURE FRONTEND                            │
│              (React/Vue/Angular - Not in scope)              │
└──────────────────────┬──────────────────────────────────────┘
                       │ HTTP/REST
                       │
┌──────────────────────▼──────────────────────────────────────┐
│                    API GATEWAY LAYER                         │
│                   (FastAPI Application)                      │
│  ┌────────────────────────────────────────────────────┐    │
│  │ Authentication Middleware / CORS / Rate Limiting   │    │
│  └────────────────────────────────────────────────────┘    │
└──────────────────────┬──────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────┐
│                    ROUTER LAYER                              │
│  ┌──────────┬──────────┬──────────┬──────────┬─────────┐  │
│  │  Auth    │  Users   │ Vehicles │ Payments │  Admin  │  │
│  │  Router  │  Router  │  Router  │  Router  │  Router │  │
│  └──────────┴──────────┴──────────┴──────────┴─────────┘  │
└──────────────────────┬──────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────┐
│                   SERVICE LAYER                              │
│  ┌──────────┬──────────┬──────────┬──────────┬─────────┐  │
│  │  Auth    │  User    │ Vehicle  │ Payment  │  Admin  │  │
│  │ Service  │ Service  │ Service  │ Service  │ Service │  │
│  └──────────┴──────────┴──────────┴──────────┴─────────┘  │
│  Business Logic, Validations, Financial Calculations        │
└──────────────────────┬──────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────┐
│                    DATA ACCESS LAYER                         │
│                   (SQLAlchemy Models)                        │
│  ┌──────────┬──────────┬──────────┬──────────┬─────────┐  │
│  │  User    │  Seller  │ Vehicle  │ Payment  │ Document│  │
│  │  Model   │  Model   │  Model   │  Model   │  Model  │  │
│  └──────────┴──────────┴──────────┴──────────┴─────────┘  │
└──────────────────────┬──────────────────────────────────────┘
                       │
┌──────────────────────▼──────────────────────────────────────┐
│                   DATABASE LAYER                             │
│                    PostgreSQL                                │
│   Users | Sellers | Buyers | Vehicles | Documents |         │
│   Payments | Transactions | Subscriptions | Refunds         │
└──────────────────────────────────────────────────────────────┘

┌──────────────────────────────────────────────────────────────┐
│                  EXTERNAL INTEGRATIONS                        │
│  ┌──────────────┐    ┌──────────────┐   ┌──────────────┐   │
│  │   Razorpay   │    │  AI Services │   │    Email     │   │
│  │   Payment    │    │  (Document   │   │   Service    │   │
│  │   Gateway    │    │  Verification)│   │  (Notify)    │   │
│  └──────────────┘    └──────────────┘   └──────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

### 1.2 Technology Stack Justification

**Backend Framework: FastAPI**
- Modern, fast, and asynchronous
- Automatic OpenAPI documentation (Swagger UI)
- Excellent type validation with Pydantic
- Easy to learn for final-year CSE students
- Production-ready with great community support

**Database: PostgreSQL**
- Robust relational database
- ACID compliance for financial transactions
- Advanced indexing and query optimization
- JSON support for flexible data storage
- Industry standard for production applications

**ORM: SQLAlchemy**
- Mature and well-documented
- Supports complex relationships
- Database migration support via Alembic
- Clear and readable query syntax

**Authentication: JWT (JSON Web Tokens)**
- Stateless authentication
- Scalable for future growth
- Industry standard
- Easy frontend integration

**Password Security: Bcrypt**
- Industry-standard password hashing
- Built-in salt generation
- Resistant to rainbow table attacks

**Payment Gateway: Razorpay**
- Popular in India
- Excellent documentation
- Test mode for development
- Supports payments and refunds

---

## 2. DATABASE ARCHITECTURE

### 2.1 Database Schema Design

#### Core Entity Tables

**1. users**
- Primary authentication table for all user types
- Fields: id, email, username, password_hash, role, is_active, created_at, updated_at

**2. seller_profiles**
- Seller-specific information
- Fields: id, user_id (FK), full_name, phone, address, city, state, pincode, verification_status, created_at, updated_at

**3. buyer_profiles**
- Buyer-specific information
- Fields: id, user_id (FK), full_name, phone, city, state, preferences, created_at, updated_at

**4. vehicles**
- Complete vehicle listing information
- Fields: id, seller_id (FK), brand, model, variant, manufacturing_year, registration_year, registration_number, fuel_type, transmission, kilometers_driven, num_owners, color, selling_price, location, engine_condition, exterior_condition, interior_condition, accident_history, service_history, modifications, description, listing_status, created_at, updated_at, approved_at, sold_at

**Listing Status Enum:**
- DRAFT
- PENDING_VERIFICATION
- PENDING_APPROVAL
- ACTIVE
- REJECTED
- SUSPENDED
- EXPIRED
- SOLD
- REMOVED

**5. vehicle_images**
- Multiple images per vehicle
- Fields: id, vehicle_id (FK), image_url, image_order, is_primary, uploaded_at

**6. vehicle_documents**
- Vehicle-related documents
- Fields: id, vehicle_id (FK), document_type, document_url, file_name, file_size, uploaded_at, verification_status

**Document Types:**
- RC (Registration Certificate)
- INSURANCE
- PUC (Pollution Under Control)
- SERVICE_RECORD
- OTHER

#### Financial Management Tables

**7. seller_advances**
- Seller advance payment tracking
- Fields: id, seller_id (FK), vehicle_id (FK), advance_percentage, selling_price, advance_amount, payment_status, payment_reference, paid_at, created_at

**8. monthly_charges**
- Monthly listing charge tracking
- Fields: id, vehicle_id (FK), seller_id (FK), charge_month, charge_year, charge_amount, charge_basis, deducted_from_advance, payment_status, deducted_at, created_at

**9. seller_balances**
- Current advance balance per vehicle
- Fields: id, vehicle_id (FK), seller_id (FK), initial_advance, total_deductions, remaining_balance, last_updated_at

**10. payment_transactions**
- All payment records
- Fields: id, user_id (FK), transaction_type, amount, currency, payment_gateway, gateway_order_id, gateway_payment_id, payment_status, payment_method, paid_at, created_at, updated_at

**Transaction Types:**
- SELLER_ADVANCE
- MONTHLY_CHARGE
- BUYER_SUBSCRIPTION
- REFUND

**11. buyer_subscriptions**
- Buyer contact-access subscriptions
- Fields: id, buyer_id (FK), payment_transaction_id (FK), subscription_amount, start_date, end_date, is_active, max_contacts, used_contacts, created_at

**12. unlocked_contacts**
- Track which sellers each buyer has unlocked
- Fields: id, buyer_subscription_id (FK), buyer_id (FK), seller_id (FK), vehicle_id (FK), unlocked_at

**13. sold_vehicles**
- Sold vehicle records and closure
- Fields: id, vehicle_id (FK), seller_id (FK), selling_price, original_advance, total_monthly_deductions, closing_charge_percentage, closing_charge_amount, refund_amount, sold_date, closure_date, refund_status, created_at

**14. refunds**
- Refund processing records
- Fields: id, sold_vehicle_id (FK), seller_id (FK), refund_amount, payment_transaction_id (FK), gateway_refund_id, refund_status, initiated_at, completed_at, failure_reason

#### Buyer Interaction Tables

**15. saved_vehicles**
- Buyer favourites
- Fields: id, buyer_id (FK), vehicle_id (FK), saved_at

**16. vehicle_comparisons**
- Comparison history (optional)
- Fields: id, buyer_id (FK), comparison_data (JSON), created_at

#### AI Integration Tables

**17. document_verifications**
- AI document verification results
- Fields: id, vehicle_document_id (FK), vehicle_id (FK), verification_type, extracted_data (JSON), verification_status, confidence_score, issues_found (JSON), processed_at

**18. vehicle_condition_reports**
- AI damage and condition assessment
- Fields: id, vehicle_id (FK), damage_detected, condition_score, damage_details (JSON), recommendations, processed_at

**19. price_recommendations**
- AI-based price suggestions
- Fields: id, vehicle_id (FK), recommended_price, price_range_min, price_range_max, factors (JSON), confidence_score, generated_at

#### Administrative Tables

**20. notifications**
- User notifications
- Fields: id, user_id (FK), notification_type, title, message, is_read, sent_at, read_at

**21. audit_logs**
- System audit trail
- Fields: id, user_id (FK), action, entity_type, entity_id, old_value (JSON), new_value (JSON), ip_address, user_agent, created_at

**22. admin_actions**
- Administrative actions log
- Fields: id, admin_user_id (FK), action_type, target_user_id (FK), target_vehicle_id (FK), reason, notes, created_at

### 2.2 Database Relationships

```
users (1) ──→ (1) seller_profiles
users (1) ──→ (1) buyer_profiles
seller_profiles (1) ──→ (*) vehicles
vehicles (1) ──→ (*) vehicle_images
vehicles (1) ──→ (*) vehicle_documents
vehicles (1) ──→ (1) seller_advances
vehicles (1) ──→ (*) monthly_charges
vehicles (1) ──→ (1) seller_balances
vehicles (1) ──→ (0..1) sold_vehicles
buyer_profiles (1) ──→ (*) buyer_subscriptions
buyer_subscriptions (1) ──→ (*) unlocked_contacts
buyer_profiles (1) ──→ (*) saved_vehicles
vehicles (1) ──→ (*) document_verifications
vehicles (1) ──→ (*) vehicle_condition_reports
vehicles (1) ──→ (*) price_recommendations
users (1) ──→ (*) notifications
users (1) ──→ (*) audit_logs
sold_vehicles (1) ──→ (0..1) refunds
```

### 2.3 Indexes Strategy

**Primary Indexes:**
- All primary keys (auto-indexed)

**Foreign Key Indexes:**
- All foreign key columns

**Search/Filter Indexes:**
- vehicles: (listing_status, brand, model, fuel_type, transmission, location, selling_price)
- vehicles: (seller_id, listing_status)
- buyer_subscriptions: (buyer_id, is_active, end_date)
- unlocked_contacts: (buyer_subscription_id, seller_id)
- saved_vehicles: (buyer_id, vehicle_id)
- payment_transactions: (user_id, transaction_type, payment_status)

**Composite Indexes:**
- vehicles: (listing_status, selling_price, manufacturing_year)
- monthly_charges: (vehicle_id, charge_month, charge_year) UNIQUE
- unlocked_contacts: (buyer_subscription_id, seller_id) for counting unique sellers

---

## 3. API MODULE STRUCTURE

### 3.1 API Modules Overview

```
/api/v1/
├── /auth              # Authentication endpoints
├── /users             # User profile management
├── /sellers           # Seller-specific operations
├── /buyers            # Buyer-specific operations
├── /vehicles          # Vehicle CRUD operations
├── /documents         # Document upload and management
├── /search            # Vehicle search and filtering
├── /favourites        # Saved vehicles
├── /subscriptions     # Buyer contact subscriptions
├── /payments          # Payment processing
├── /refunds           # Refund management
├── /notifications     # Notification management
├── /admin             # Administrative operations
└── /ai                # AI service integration
```

### 3.2 Detailed API Endpoints

#### Authentication Module (`/api/v1/auth`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/register` | User registration | No |
| POST | `/login` | User login | No |
| POST | `/logout` | User logout | Yes |
| POST | `/refresh` | Refresh access token | Yes |
| POST | `/forgot-password` | Request password reset | No |
| POST | `/reset-password` | Reset password with token | No |
| GET | `/me` | Get current user info | Yes |

#### User Management (`/api/v1/users`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/profile` | Get user profile | Yes |
| PUT | `/profile` | Update user profile | Yes |
| PATCH | `/change-password` | Change password | Yes |

#### Seller Operations (`/api/v1/sellers`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/profile` | Get seller profile | Yes (Seller) |
| PUT | `/profile` | Update seller profile | Yes (Seller) |
| GET | `/vehicles` | Get seller's vehicles | Yes (Seller) |
| GET | `/financial-summary` | Get financial overview | Yes (Seller) |
| GET | `/balance/{vehicle_id}` | Get vehicle balance | Yes (Seller) |

#### Buyer Operations (`/api/v1/buyers`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/profile` | Get buyer profile | Yes (Buyer) |
| PUT | `/profile` | Update buyer profile | Yes (Buyer) |
| GET | `/subscription/status` | Get subscription status | Yes (Buyer) |
| GET | `/unlocked-contacts` | Get unlocked sellers | Yes (Buyer) |

#### Vehicle Management (`/api/v1/vehicles`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/` | Create vehicle listing | Yes (Seller) |
| GET | `/{vehicle_id}` | Get vehicle details | Conditional |
| PUT | `/{vehicle_id}` | Update vehicle listing | Yes (Seller) |
| DELETE | `/{vehicle_id}` | Delete vehicle listing | Yes (Seller) |
| POST | `/{vehicle_id}/mark-sold` | Mark vehicle as sold | Yes (Seller) |
| GET | `/{vehicle_id}/images` | Get vehicle images | Conditional |
| POST | `/{vehicle_id}/images` | Upload vehicle images | Yes (Seller) |
| DELETE | `/images/{image_id}` | Delete vehicle image | Yes (Seller) |

#### Document Management (`/api/v1/documents`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/upload/{vehicle_id}` | Upload document | Yes (Seller) |
| GET | `/vehicle/{vehicle_id}` | Get vehicle documents | Yes (Owner/Admin) |
| GET | `/{document_id}` | Get document details | Yes (Owner/Admin) |
| DELETE | `/{document_id}` | Delete document | Yes (Seller) |

#### Search & Discovery (`/api/v1/search`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/vehicles` | Search vehicles | No |
| POST | `/vehicles/advanced` | Advanced search | No |
| POST | `/compare` | Compare vehicles | Yes (Buyer) |

#### Favourites (`/api/v1/favourites`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/` | Get saved vehicles | Yes (Buyer) |
| POST | `/{vehicle_id}` | Save vehicle | Yes (Buyer) |
| DELETE | `/{vehicle_id}` | Remove saved vehicle | Yes (Buyer) |

#### Subscriptions (`/api/v1/subscriptions`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/purchase` | Purchase subscription | Yes (Buyer) |
| GET | `/current` | Get current subscription | Yes (Buyer) |
| GET | `/history` | Get subscription history | Yes (Buyer) |
| POST | `/unlock-contact/{vehicle_id}` | Unlock seller contact | Yes (Buyer) |

#### Payments (`/api/v1/payments`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/seller-advance/create-order` | Create advance payment order | Yes (Seller) |
| POST | `/seller-advance/verify` | Verify advance payment | Yes (Seller) |
| POST | `/subscription/create-order` | Create subscription order | Yes (Buyer) |
| POST | `/subscription/verify` | Verify subscription payment | Yes (Buyer) |
| POST | `/webhook` | Razorpay webhook | No (Verified) |
| GET | `/transactions` | Get payment history | Yes |

#### Refunds (`/api/v1/refunds`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/request/{vehicle_id}` | Request refund | Yes (Seller) |
| GET | `/{refund_id}/status` | Get refund status | Yes (Seller) |
| GET | `/history` | Get refund history | Yes (Seller) |

#### Notifications (`/api/v1/notifications`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/` | Get user notifications | Yes |
| PUT | `/{notification_id}/read` | Mark as read | Yes |
| PUT | `/read-all` | Mark all as read | Yes |
| DELETE | `/{notification_id}` | Delete notification | Yes |

#### Admin Operations (`/api/v1/admin`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| GET | `/users` | List all users | Yes (Admin) |
| GET | `/users/{user_id}` | Get user details | Yes (Admin) |
| PATCH | `/users/{user_id}/status` | Update user status | Yes (Admin) |
| GET | `/vehicles/pending` | Get pending vehicles | Yes (Admin) |
| POST | `/vehicles/{vehicle_id}/approve` | Approve vehicle | Yes (Admin) |
| POST | `/vehicles/{vehicle_id}/reject` | Reject vehicle | Yes (Admin) |
| POST | `/vehicles/{vehicle_id}/suspend` | Suspend vehicle | Yes (Admin) |
| GET | `/documents/pending` | Get pending documents | Yes (Admin) |
| POST | `/documents/{doc_id}/verify` | Verify document | Yes (Admin) |
| GET | `/payments` | Get all payments | Yes (Admin) |
| GET | `/refunds/pending` | Get pending refunds | Yes (Admin) |
| POST | `/refunds/{refund_id}/process` | Process refund | Yes (Admin) |
| GET | `/audit-logs` | Get audit logs | Yes (Admin) |

#### AI Integration (`/api/v1/ai`)

| Method | Endpoint | Description | Auth Required |
|--------|----------|-------------|---------------|
| POST | `/verify-document/{document_id}` | Trigger document verification | Yes (System) |
| POST | `/assess-condition/{vehicle_id}` | Trigger condition assessment | Yes (System) |
| POST | `/recommend-price/{vehicle_id}` | Get price recommendation | Yes (System) |
| POST | `/compare-vehicles` | Generate comparison summary | Yes (Buyer) |
| GET | `/verification-status/{document_id}` | Get verification status | Yes |

---

## 4. BUSINESS LOGIC IMPLEMENTATION

### 4.1 Seller Advance Payment Logic

**Configuration:**
```python
SELLER_ADVANCE_PERCENTAGE_MIN = 10  # 10%
SELLER_ADVANCE_PERCENTAGE_MAX = 12  # 12%
SELLER_ADVANCE_PERCENTAGE = 10  # Current: 10% (configurable)
```

**Flow:**
1. Seller creates vehicle listing → Status: DRAFT
2. Seller submits for verification → Status: PENDING_VERIFICATION
3. AI/Admin verifies documents
4. Admin approves → Status: PENDING_APPROVAL
5. System calculates advance: `advance = selling_price * (SELLER_ADVANCE_PERCENTAGE / 100)`
6. Payment order created via Razorpay
7. Seller completes payment
8. Backend verifies payment signature
9. Update seller_advances table
10. Create seller_balances record
11. Update vehicle status → ACTIVE
12. Send notification to seller

**Code Structure:**
```python
# services/financial_service.py
def calculate_seller_advance(selling_price: float) -> float:
    return selling_price * (SELLER_ADVANCE_PERCENTAGE / 100)

def create_advance_payment_order(vehicle_id: int, seller_id: int) -> dict:
    # Create Razorpay order
    # Store transaction
    # Return order details

def verify_advance_payment(payment_id: str, order_id: str, signature: str) -> bool:
    # Verify Razorpay signature
    # Update payment status
    # Activate vehicle listing
    # Update seller balance
```

### 4.2 Monthly Listing Charge Logic

**Configuration:**
```python
MONTHLY_CHARGE_PERCENTAGE = 1  # 1% per month
MONTHLY_CHARGE_BASIS = "SELLING_PRICE"  # or "REMAINING_BALANCE"
```

**Flow:**
1. Scheduled job runs monthly (1st of each month)
2. Identify all ACTIVE vehicles
3. For each vehicle:
   - Check if already charged for current month
   - Calculate charge: `charge = selling_price * (MONTHLY_CHARGE_PERCENTAGE / 100)`
   - Check if seller_balance.remaining_balance >= charge
   - If sufficient: deduct from balance
   - If insufficient: mark listing as EXPIRED
   - Create monthly_charges record
   - Update seller_balances
   - Send notification
4. Prevent duplicate deductions using unique constraint: (vehicle_id, charge_month, charge_year)

**Code Structure:**
```python
# services/financial_service.py
def process_monthly_charges():
    active_vehicles = get_active_vehicles()
    current_month = datetime.now().month
    current_year = datetime.now().year
    
    for vehicle in active_vehicles:
        if already_charged(vehicle.id, current_month, current_year):
            continue
        
        charge_amount = calculate_monthly_charge(vehicle.selling_price)
        balance = get_seller_balance(vehicle.id)
        
        if balance.remaining_balance >= charge_amount:
            deduct_from_balance(vehicle.id, charge_amount)
            create_monthly_charge_record(vehicle.id, charge_amount)
        else:
            expire_listing(vehicle.id)
            notify_seller_expired(vehicle.seller_id)
```

### 4.3 Buyer Contact Subscription Logic

**Configuration:**
```python
SUBSCRIPTION_AMOUNT = 1000  # ₹1,000
SUBSCRIPTION_DURATION_DAYS = 7
MAX_UNIQUE_CONTACTS = 5
```

**Flow:**
1. Buyer initiates subscription purchase
2. Create Razorpay order for ₹1,000
3. Buyer completes payment
4. Backend verifies payment
5. Create buyer_subscriptions record:
   - start_date = now
   - end_date = now + 7 days
   - is_active = True
   - max_contacts = 5
   - used_contacts = 0
6. Send confirmation notification

**Contact Unlocking Flow:**
1. Buyer requests contact for vehicle_id
2. Verify buyer has active subscription
3. Check subscription expiry: `now <= end_date`
4. Count unique sellers already unlocked: `SELECT COUNT(DISTINCT seller_id) FROM unlocked_contacts WHERE buyer_subscription_id = ?`
5. If count < 5:
   - Check if this seller already unlocked
   - If new seller: increment used_contacts
   - If existing seller: no increment (same seller, different vehicle)
   - Return seller contact info
6. If count >= 5: reject with error "Contact limit reached"
7. If expired: reject with error "Subscription expired"

**Code Structure:**
```python
# services/subscription_service.py
def unlock_seller_contact(buyer_id: int, vehicle_id: int) -> dict:
    subscription = get_active_subscription(buyer_id)
    
    if not subscription:
        raise NoActiveSubscriptionError()
    
    if subscription.end_date < datetime.now():
        raise SubscriptionExpiredError()
    
    vehicle = get_vehicle(vehicle_id)
    seller_id = vehicle.seller_id
    
    # Count unique sellers
    unique_sellers = count_unique_unlocked_sellers(subscription.id)
    
    # Check if seller already unlocked
    already_unlocked = check_seller_unlocked(subscription.id, seller_id)
    
    if not already_unlocked and unique_sellers >= MAX_UNIQUE_CONTACTS:
        raise ContactLimitExceededError()
    
    if not already_unlocked:
        create_unlocked_contact_record(subscription.id, buyer_id, seller_id, vehicle_id)
        increment_used_contacts(subscription.id)
    
    seller = get_seller_profile(seller_id)
    return {
        "phone": seller.phone,
        "email": seller.email,
        "name": seller.full_name
    }
```

### 4.4 Sold Vehicle and Refund Logic

**Configuration:**
```python
CLOSING_CHARGE_PERCENTAGE_MIN = 3  # 3%
CLOSING_CHARGE_PERCENTAGE_MAX = 5  # 5%
CLOSING_CHARGE_PERCENTAGE = 3  # Current: 3% (configurable)
```

**Flow:**
1. Seller marks vehicle as sold
2. Update vehicle status → SOLD
3. Remove from public search
4. Calculate financials:
   - original_advance = seller_balances.initial_advance
   - total_deductions = SUM(monthly_charges.charge_amount)
   - closing_charge = original_advance * (CLOSING_CHARGE_PERCENTAGE / 100)
   - refund_amount = original_advance - total_deductions - closing_charge
5. Create sold_vehicles record
6. If refund_amount > 0:
   - Create refunds record
   - Initiate Razorpay refund
   - Update refund status upon confirmation
7. Send notification to seller

**Code Structure:**
```python
# services/financial_service.py
def process_vehicle_sold(vehicle_id: int, seller_id: int) -> dict:
    # Update vehicle status
    update_vehicle_status(vehicle_id, "SOLD")
    
    # Get financial data
    balance = get_seller_balance(vehicle_id)
    original_advance = balance.initial_advance
    total_deductions = get_total_monthly_deductions(vehicle_id)
    
    # Calculate closing charge
    closing_charge = original_advance * (CLOSING_CHARGE_PERCENTAGE / 100)
    
    # Calculate refund
    refund_amount = original_advance - total_deductions - closing_charge
    
    # Create sold vehicle record
    sold_vehicle = create_sold_vehicle_record(
        vehicle_id, seller_id, original_advance,
        total_deductions, closing_charge, refund_amount
    )
    
    # Process refund if applicable
    if refund_amount > 0:
        initiate_refund(sold_vehicle.id, seller_id, refund_amount)
    
    return {
        "original_advance": original_advance,
        "total_deductions": total_deductions,
        "closing_charge": closing_charge,
        "refund_amount": refund_amount
    }
```

---

## 5. SECURITY ARCHITECTURE

### 5.1 Authentication & Authorization

**JWT Token Structure:**
```json
{
  "sub": "user_id",
  "email": "user@example.com",
  "role": "SELLER|BUYER|ADMIN",
  "exp": "expiration_timestamp",
  "iat": "issued_at_timestamp"
}
```

**Password Security:**
- Bcrypt hashing with auto-generated salt
- Minimum password length: 8 characters
- Password complexity requirements (optional)
- Rate limiting on login attempts

**Authorization Levels:**
1. **Public:** No authentication required (search, public vehicle details)
2. **Authenticated:** Valid JWT token required
3. **Role-Based:** Specific role required (Seller/Buyer/Admin)
4. **Ownership:** User must own the resource

**Implementation:**
```python
# core/security.py
def create_access_token(user_id: int, email: str, role: str) -> str:
    # Create JWT token

def verify_token(token: str) -> dict:
    # Verify and decode JWT token

def hash_password(password: str) -> str:
    # Bcrypt hashing

def verify_password(plain_password: str, hashed_password: str) -> bool:
    # Verify password

# core/dependencies.py
def get_current_user(token: str) -> User:
    # Extract and validate user from token

def require_role(required_role: str):
    # Role-based authorization decorator

def require_ownership(resource_type: str):
    # Ownership verification decorator
```

### 5.2 Data Protection

**Sensitive Data Handling:**
1. Seller phone/email never in public API responses
2. Payment credentials in environment variables only
3. Razorpay signature verification on all payments
4. Database credentials secured
5. HTTPS enforcement in production

**File Upload Security:**
- File type validation (whitelist)
- File size limits
- Virus scanning (optional)
- Secure file storage with access control
- Private documents accessible only to owner/admin

**Rate Limiting:**
- Login endpoint: 5 attempts per 15 minutes
- OTP endpoint: 3 attempts per hour
- API endpoints: 100 requests per minute per user

### 5.3 Payment Security

**Razorpay Integration Security:**
1. Never expose Key Secret in frontend
2. All payment verification on backend only
3. Signature verification mandatory
4. Webhook signature verification
5. Idempotency keys for all operations
6. Transaction logging
7. Duplicate payment prevention

**Financial Operation Security:**
1. All calculations on backend
2. No client-side financial logic
3. Transaction atomicity (database transactions)
4. Audit trail for all financial operations
5. Refund verification before processing

---

## 6. AI INTEGRATION ARCHITECTURE

### 6.1 AI Service Interface Design

**AI Services (Mock/Real):**
1. Document Classification
2. OCR Text Extraction
3. Document Verification
4. Suspicious Content Detection
5. Vehicle Damage Detection
6. Condition Assessment
7. Price Recommendation
8. Comparison Summary Generation
9. Natural Language Search

**Implementation Approach:**
- Create abstract interfaces for each AI service
- Implement mock versions for testing
- Real implementations when services available
- Clear indication of mock vs real results
- Never represent mock as actual AI output

**Code Structure:**
```python
# services/ai_service.py
class AIServiceInterface:
    def verify_document(self, document_id: int) -> dict:
        raise NotImplementedError

class MockAIService(AIServiceInterface):
    def verify_document(self, document_id: int) -> dict:
        # Return mock verification result
        return {
            "is_mock": True,
            "status": "VERIFIED",
            "confidence": 0.85
        }

class RealAIService(AIServiceInterface):
    def verify_document(self, document_id: int) -> dict:
        # Call actual AI service
        # Return real result
        pass

# Configuration determines which implementation to use
ai_service = MockAIService() if USE_MOCK_AI else RealAIService()
```

### 6.2 AI Result Storage

All AI results stored in respective tables with:
- Processing status
- Confidence scores
- Timestamps
- Raw result data (JSON)
- Error information if failed

---

## 7. TESTING STRATEGY

### 7.1 Test Categories

**1. Unit Tests**
- Service layer functions
- Financial calculations
- Validation logic
- Utility functions

**2. Integration Tests**
- API endpoint tests
- Database operations
- Authentication flow
- Payment verification

**3. Business Logic Tests**
- Seller advance calculation
- Monthly charge deduction
- Contact unlocking logic
- Refund calculation
- Duplicate prevention

**4. Security Tests**
- Authorization checks
- Ownership validation
- Payment verification
- SQL injection prevention

### 7.2 Test Framework

**Tools:**
- pytest for test execution
- FastAPI TestClient for API testing
- pytest-asyncio for async tests
- pytest-cov for coverage reporting

**Test Structure:**
```
tests/
├── conftest.py                 # Shared fixtures
├── test_auth.py                # Authentication tests
├── test_users.py               # User management tests
├── test_vehicles.py            # Vehicle CRUD tests
├── test_documents.py           # Document upload tests
├── test_search.py              # Search functionality tests
├── test_financial.py           # Financial calculation tests
├── test_subscriptions.py       # Subscription tests
├── test_payments.py            # Payment integration tests
├── test_refunds.py             # Refund processing tests
└── test_admin.py               # Admin operation tests
```

### 7.3 Critical Test Cases

**Seller Advance:**
- Calculate correct percentage
- Verify payment before activation
- Reject invalid signatures
- Handle payment failures

**Monthly Charges:**
- Deduct correct amount
- Prevent duplicate deductions
- Expire listing when balance exhausted
- Handle concurrent deductions

**Buyer Subscription:**
- Verify ₹1,000 payment
- Create 7-day access period
- Count unique sellers correctly
- Reject 6th unique seller
- Reject expired subscriptions
- Allow same seller multiple times

**Sold Vehicle:**
- Calculate closing charge correctly
- Calculate refund accurately
- Prevent duplicate sold marking
- Process refund correctly

---

## 8. DEPLOYMENT ARCHITECTURE

### 8.1 Environment Configuration

**Environments:**
1. **Development:** Local development with SQLite/PostgreSQL
2. **Testing:** Test environment with test database
3. **Production:** Production environment with production database

**Environment Variables:**
```bash
# Application
APP_NAME=car-marketplace
APP_ENV=development
DEBUG=True
SECRET_KEY=your-secret-key

# Database
DATABASE_URL=postgresql://user:password@localhost:5432/car_marketplace
DATABASE_ECHO=False

# JWT
JWT_SECRET_KEY=your-jwt-secret
JWT_ALGORITHM=HS256
JWT_ACCESS_TOKEN_EXPIRE_MINUTES=30

# Razorpay
RAZORPAY_KEY_ID=your-test-key-id
RAZORPAY_KEY_SECRET=your-test-key-secret
RAZORPAY_WEBHOOK_SECRET=your-webhook-secret

# File Storage
UPLOAD_DIR=./uploads
MAX_FILE_SIZE=10485760  # 10MB

# Email (Optional)
SMTP_HOST=smtp.gmail.com
SMTP_PORT=587
SMTP_USER=your-email@gmail.com
SMTP_PASSWORD=your-app-password

# AI Services (Future)
AI_SERVICE_URL=http://ai-service:8000
AI_SERVICE_API_KEY=your-ai-api-key
USE_MOCK_AI=True

# Configuration
SELLER_ADVANCE_PERCENTAGE=10
MONTHLY_CHARGE_PERCENTAGE=1
CLOSING_CHARGE_PERCENTAGE=3
SUBSCRIPTION_AMOUNT=1000
SUBSCRIPTION_DURATION_DAYS=7
MAX_UNIQUE_CONTACTS=5
```

### 8.2 Deployment Steps

**Prerequisites:**
- Python 3.12+
- PostgreSQL 14+
- pip or poetry

**Initial Setup:**
```bash
# Clone repository
git clone <repository-url>
cd car-marketplace

# Create virtual environment
python -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -r requirements.txt

# Set environment variables
cp .env.example .env
# Edit .env with your configuration

# Run database migrations
alembic upgrade head

# Start application
uvicorn app.main:app --reload
```

**Production Deployment:**
- Use gunicorn or uvicorn workers
- Nginx reverse proxy
- SSL/TLS certificates
- Database connection pooling
- Background job scheduler (APScheduler)
- Logging and monitoring
- Backup strategy

---

## 9. PROJECT STRUCTURE (DETAILED)

```
Car-Marketplace/
│
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py                      # FastAPI application entry point
│   │   │
│   │   ├── core/                        # Core configuration and utilities
│   │   │   ├── __init__.py
│   │   │   ├── config.py                # Configuration management
│   │   │   ├── database.py              # Database connection and session
│   │   │   ├── security.py              # JWT, password hashing, auth
│   │   │   └── dependencies.py          # FastAPI dependencies
│   │   │
│   │   ├── models/                      # SQLAlchemy database models
│   │   │   ├── __init__.py
│   │   │   ├── user.py                  # User model
│   │   │   ├── seller.py                # Seller profile model
│   │   │   ├── buyer.py                 # Buyer profile model
│   │   │   ├── vehicle.py               # Vehicle listing model
│   │   │   ├── document.py              # Vehicle document model
│   │   │   ├── payment.py               # Payment transaction model
│   │   │   ├── subscription.py          # Buyer subscription model
│   │   │   ├── transaction.py           # Financial transaction models
│   │   │   ├── refund.py                # Refund model
│   │   │   ├── notification.py          # Notification model
│   │   │   └── audit_log.py             # Audit log model
│   │   │
│   │   ├── schemas/                     # Pydantic schemas for validation
│   │   │   ├── __init__.py
│   │   │   ├── auth.py                  # Auth request/response schemas
│   │   │   ├── user.py                  # User schemas
│   │   │   ├── seller.py                # Seller schemas
│   │   │   ├── buyer.py                 # Buyer schemas
│   │   │   ├── vehicle.py               # Vehicle schemas
│   │   │   ├── document.py              # Document schemas
│   │   │   ├── payment.py               # Payment schemas
│   │   │   └── subscription.py          # Subscription schemas
│   │   │
│   │   ├── routers/                     # API route handlers
│   │   │   ├── __init__.py
│   │   │   ├── auth.py                  # Authentication endpoints
│   │   │   ├── users.py                 # User management endpoints
│   │   │   ├── sellers.py               # Seller-specific endpoints
│   │   │   ├── buyers.py                # Buyer-specific endpoints
│   │   │   ├── vehicles.py              # Vehicle CRUD endpoints
│   │   │   ├── documents.py             # Document management endpoints
│   │   │   ├── search.py                # Search and filter endpoints
│   │   │   ├── favourites.py            # Saved vehicles endpoints
│   │   │   ├── subscriptions.py         # Subscription endpoints
│   │   │   ├── payments.py              # Payment endpoints
│   │   │   ├── refunds.py               # Refund endpoints
│   │   │   ├── admin.py                 # Admin endpoints
│   │   │   ├── notifications.py         # Notification endpoints
│   │   │   └── ai.py                    # AI integration endpoints
│   │   │
│   │   ├── services/                    # Business logic layer
│   │   │   ├── __init__.py
│   │   │   ├── auth_service.py          # Authentication service
│   │   │   ├── user_service.py          # User management service
│   │   │   ├── vehicle_service.py       # Vehicle management service
│   │   │   ├── document_service.py      # Document service
│   │   │   ├── search_service.py        # Search service
│   │   │   ├── financial_service.py     # Financial calculations
│   │   │   ├── subscription_service.py  # Subscription logic
│   │   │   ├── payment_service.py       # Payment processing
│   │   │   ├── refund_service.py        # Refund processing
│   │   │   ├── notification_service.py  # Notification service
│   │   │   └── ai_service.py            # AI integration service
│   │   │
│   │   ├── utils/                       # Utility functions
│   │   │   ├── __init__.py
│   │   │   ├── file_validation.py       # File upload validation
│   │   │   └── response.py              # Standard response formatters
│   │   │
│   │   └── middleware/                  # Custom middleware
│   │       ├── __init__.py
│   │       └── logging_middleware.py    # Request logging
│   │
│   ├── tests/                           # Test suite
│   │   ├── conftest.py                  # Pytest configuration
│   │   ├── test_auth.py
│   │   ├── test_users.py
│   │   ├── test_vehicles.py
│   │   ├── test_documents.py
│   │   ├── test_search.py
│   │   ├── test_financial.py
│   │   ├── test_subscriptions.py
│   │   ├── test_payments.py
│   │   ├── test_refunds.py
│   │   └── test_admin.py
│   │
│   ├── alembic/                         # Database migrations
│   │   ├── versions/
│   │   ├── env.py
│   │   └── script.py.mako
│   │
│   ├── uploads/                         # File upload directory
│   │   ├── vehicles/
│   │   └── documents/
│   │
│   ├── .env.example                     # Example environment variables
│   ├── .gitignore                       # Git ignore file
│   ├── alembic.ini                      # Alembic configuration
│   ├── requirements.txt                 # Python dependencies
│   ├── pytest.ini                       # Pytest configuration
│   └── README.md                        # Setup instructions
│
├── BACKEND_IMPLEMENTATION_PLAN.md       # This document
├── BACKEND_REQUIREMENTS_TRACKER.md      # Requirements tracking
└── WebDevloper3.docx                    # Original requirements
```

---

## 10. IMPLEMENTATION PHASES SUMMARY

### Phase 0: Initial Analysis (CURRENT)
- ✅ Read requirements document
- ✅ Create implementation plan
- ✅ Create requirements tracker
- ⏸️ Wait for approval

### Phase 1: Project Setup
- FastAPI application structure
- Database connection
- Environment configuration
- Logging and error handling
- Health check endpoint
- API documentation

### Phase 2: Database Design
- Create all SQLAlchemy models
- Define relationships
- Create Alembic migrations
- Test database creation

### Phase 3: Authentication & Authorization
- User registration and login
- JWT implementation
- Password hashing
- Role-based access control
- Protected endpoints

### Phase 4: Seller & Buyer Management
- Profile CRUD operations
- Authorization checks
- Profile validation

### Phase 5: Vehicle Management
- Vehicle CRUD operations
- Listing status management
- Ownership validation
- Status transitions

### Phase 6: Image & Document Management
- File upload functionality
- File validation
- Storage management
- Access control

### Phase 7: Buyer Search & Discovery
- Search implementation
- Filtering logic
- Pagination
- Sorting
- Favourites

### Phase 8: Seller Financial Management
- Advance calculation
- Monthly charge system
- Balance tracking
- Listing expiry

### Phase 9: Buyer Contact Subscription
- Subscription payment
- Contact unlocking logic
- Unique seller counting
- Expiry handling

### Phase 10: AI Integration
- Service interfaces
- Mock implementations
- Result storage

### Phase 11: Sold Vehicles & Refunds
- Mark as sold
- Closing charge calculation
- Refund calculation
- Refund processing

### Phase 12: Admin & Notifications
- Admin APIs
- Notification system
- Audit logging

### Phase 13: Razorpay Integration
- Order creation
- Payment verification
- Webhook handling
- Refund processing

### Phase 14: Final Validation
- Complete testing
- Documentation
- Deployment preparation

---

## 11. CONFIGURATION PARAMETERS

### Business Rules Configuration

```python
# Financial Configuration
SELLER_ADVANCE_PERCENTAGE = 10          # 10-12% (currently 10%)
MONTHLY_CHARGE_PERCENTAGE = 1           # 1% per month
MONTHLY_CHARGE_BASIS = "SELLING_PRICE"  # or "REMAINING_BALANCE"
CLOSING_CHARGE_PERCENTAGE = 3           # 3-5% (currently 3%)

# Subscription Configuration
SUBSCRIPTION_AMOUNT = 1000              # ₹1,000
SUBSCRIPTION_DURATION_DAYS = 7          # 7 days
MAX_UNIQUE_CONTACTS = 5                 # 5 unique sellers

# File Upload Limits
MAX_IMAGE_SIZE = 5 * 1024 * 1024       # 5MB
MAX_DOCUMENT_SIZE = 10 * 1024 * 1024    # 10MB
MAX_IMAGES_PER_VEHICLE = 20
ALLOWED_IMAGE_TYPES = ["image/jpeg", "image/png", "image/webp"]
ALLOWED_DOCUMENT_TYPES = ["application/pdf", "image/jpeg", "image/png"]

# Rate Limiting
LOGIN_RATE_LIMIT = "5/15minutes"
API_RATE_LIMIT = "100/minute"
```

---

## 12. RISKS AND MITIGATION

### Technical Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Payment gateway downtime | High | Implement retry mechanism, queue system |
| Database connection loss | High | Connection pooling, automatic reconnection |
| Concurrent deductions | High | Database transactions, unique constraints |
| File storage issues | Medium | Validation, error handling, backup strategy |
| AI service unavailability | Low | Use mock services, graceful degradation |

### Business Risks

| Risk | Impact | Mitigation |
|------|--------|------------|
| Unclear financial rules | High | Use configurable parameters, easy to change |
| Payment verification failures | High | Robust verification, manual review option |
| Contact limit bypass attempts | Medium | Server-side counting, audit logs |
| Duplicate payment processing | High | Idempotency keys, transaction logging |

---

## 13. SUCCESS CRITERIA

The backend implementation will be considered successful when:

1. ✅ All 25 requirement sections are implemented
2. ✅ All API endpoints are functional and documented
3. ✅ All financial calculations are accurate
4. ✅ Payment integration works in Test Mode
5. ✅ Authorization and security controls are in place
6. ✅ All automated tests pass
7. ✅ Database migrations are complete
8. ✅ Code is understandable by a final-year CSE student
9. ✅ Documentation is complete
10. ✅ Application can be deployed successfully

---

## 14. INTERVIEW PREPARATION NOTES

### Key Technical Concepts to Explain

**1. Why FastAPI?**
- Fast and modern Python framework
- Automatic API documentation
- Type checking with Pydantic
- Asynchronous support

**2. Database Design Decisions**
- Relational database for data integrity
- Foreign keys for relationships
- Indexes for search performance
- Separate tables for financial records

**3. Authentication Approach**
- JWT for stateless authentication
- Bcrypt for password security
- Role-based access control
- Token expiration for security

**4. Financial Logic**
- Configurable percentages for future changes
- Transaction logs for audit trail
- Duplicate prevention with unique constraints
- Balance tracking for transparency

**5. Payment Security**
- Backend verification only
- Signature verification
- Webhook validation
- No trust in frontend

**6. Subscription Logic**
- Count unique sellers, not vehicles
- Same seller = no additional count
- Server-side authorization
- Expiry based on payment date

---

## 15. NEXT STEPS

**Immediate Actions Required:**

1. **Review this implementation plan**
2. **Confirm technology stack approval**
3. **Confirm business rule configurations**
4. **Approve proceeding to Phase 1**

**Once Approved:**

1. Create backend project structure
2. Set up FastAPI application
3. Configure PostgreSQL connection
4. Create initial database models
5. Begin systematic implementation phase by phase

---

## DOCUMENT STATUS: AWAITING APPROVAL

**This plan requires explicit approval before proceeding to implementation.**

Please review:
- Architecture design
- Technology choices
- Database schema
- API structure
- Business logic implementation
- Security approach
- Testing strategy

**Questions to Address:**
1. Are the technology choices acceptable?
2. Is the database design appropriate?
3. Are the financial calculation approaches correct?
4. Any modifications needed before starting?

---

**END OF IMPLEMENTATION PLAN**
