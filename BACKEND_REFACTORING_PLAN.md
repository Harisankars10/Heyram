# BACKEND REFACTORING PLAN
## Car Marketplace Platform - Complete Refactoring for 25 Requirements

**Date:** December 8, 2026  
**Status:** ✅ Completed & Verified (December 12, 2026) — See [REFACTORING_PROGRESS.md](./REFACTORING_PROGRESS.md) and [PHASE_5_TEST_SUMMARY.md](./PHASE_5_TEST_SUMMARY.md)  
**Goal:** Refactor backend to strictly satisfy all 25 requirements from WebDevloper3.docx with production-ready quality

---

## CRITICAL ISSUES TO FIX

### Phase 1: Core Infrastructure Fixes (CRITICAL)

#### 1.1 Database Portability (SQLite + PostgreSQL)
- [ ] Fix `app/core/database.py`:
  - Use `declarative_base()` from `sqlalchemy.orm`
  - Conditional `pool_size`/`max_overflow` (not for SQLite)
  - SQLite `connect_args={"check_same_thread": False}`
  - Fix `check_db_connection()` to use `text("SELECT 1")`
- [ ] Fix all models to use portable types:
  - Replace `Enum` with `Enum(..., native_enum=False)`
  - Use `Text` instead of PostgreSQL-specific types
  - Fix JSON column handling (portable `JSON` type)
- [ ] Rebuild Alembic migrations:
  - Enable `render_as_batch=True` in `alembic/env.py`
  - Create clean, portable migration
  - Test on both SQLite and PostgreSQL

#### 1.2 Routing & Serialization Fixes
- [ ] Remove duplicate `get_db()` from `app/core/dependencies.py`
- [ ] Fix JSON serialization errors:
  - Use `jsonable_encoder` for datetime/Decimal
  - Preserve 201 status codes for create operations
- [ ] Replace deprecated `@app.on_event` with `lifespan` context manager
- [ ] Fix `pytest.ini`: Add `pythonpath = .`
- [ ] Fix passlib/bcrypt compatibility

#### 1.3 Optional Authentication for Public Endpoints
- [ ] Use `HTTPBearer(auto_error=False)` for:
  - `GET /api/v1/vehicles/{vehicle_id}` (unauthenticated can view ACTIVE)
  - `GET /api/v1/vehicles/{vehicle_id}/images` (public images)

#### 1.4 Clean OpenAPI Documentation
- [ ] Fix duplicate router tags
- [ ] Document all request/response schemas
- [ ] Document auth requirements per endpoint
- [ ] Document error responses

---

### Phase 2: Model/Schema/Service Alignment

#### 2.1 Fix ORM Attribute Mismatches
- [ ] `BuyerProfile`: Align `budget_min`, `budget_max`, `preferred_brands`, `preferred_fuel_type`
- [ ] `PaymentTransaction`:
  - Rename `.metadata` → `payment_metadata`
  - Use `User.id` (not profile IDs) in `user_id`
  - Map Razorpay payment methods safely
  - Align `PaymentStatus` enum (`COMPLETED` vs `PAID`)
- [ ] `VehicleImage` / `VehicleDocument`:
  - Align field names (`image_order`, `image_url`, `file_name`, `file_size`)
  - Fix `verification_status` handling
- [ ] `Vehicle`: Use `listing_status` not `status`; `selling_price` not `price`
- [ ] Fix all `vehicle.year` → `vehicle.manufacturing_year`
- [ ] Fix `SellerAdvance.amount` → `advance_amount`
- [ ] Fix `MonthlyCharge.amount` → `charge_amount`
- [ ] Fix `SellerBalance.current_balance` → `remaining_balance`

#### 2.2 Fix Service Layer Issues
- [ ] `AdminService`:
  - Fix `Vehicle.status` → `Vehicle.listing_status`
  - Fix `NotificationType.ADMIN_ACTION` → `NotificationType.ADMIN`
  - Fix unawaited async notification calls
- [ ] `SoldVehicleService`:
  - Retrieve original advance from `SellerAdvance`/`PaymentTransaction`
  - Sum monthly deductions correctly
  - Add `closing_charge_percentage` from settings
- [ ] `RefundService`:
  - Implement real Razorpay refund call (mocked in tests)
  - Remove fake random `rfnd_...` generator
  - Only mark `COMPLETED` on gateway confirmation
- [ ] `AIService`:
  - Fix `Decimal * float` in `recommend_price`
  - Use proper JSON serialization for AI data
  - Change `VehicleConditionReport.damage_detected` to `Boolean`
  - Fix `VehicleComparison.comparison_data` to `Text`/`JSON`
- [ ] `UserService`:
  - Fix all attribute name mismatches
  - Fix financial field references

#### 2.3 Consolidate Duplicate Flows
- [ ] **Payment/Financial/Subscription**: Merge overlapping routes from:
  - `routers/payments.py`
  - `routers/sellers.py` (financial endpoints)
  - `routers/buyers.py` (subscription endpoints)
  - Keep ONE canonical implementation per operation
- [ ] Remove or fix broken endpoints:
  - `/sellers/vehicles`
  - `/sellers/balance/{vehicle_id}`
  - `/buyers/subscription/status`
  - `/buyers/saved-vehicles`
  - `/buyers/unlocked-contacts`

---

### Phase 3: Security Vulnerabilities

#### 3.1 Critical Security Fixes
- [ ] **Block Admin Registration**: Reject `role="ADMIN"` in `/api/v1/auth/register` with 403
- [ ] **Session Management**:
  - Implement database-backed token revocation (blacklist)
  - Add `jti` check in `get_current_user`
  - Reject default `SECRET_KEY` in production
- [ ] **Payment Security**:
  - Always verify HMAC signatures with `hmac.compare_digest`
  - Fail closed if `RAZORPAY_KEY_SECRET` missing
  - Verify `payment.fetch()` status is `captured`
  - Enforce idempotency on all payment operations
- [ ] **Listing Approval Workflow**:
  - Transition to `PENDING_APPROVAL` after document verification
  - Transition to `ACTIVE` only after advance payment verified
- [ ] **Contact Privacy**:
  - Never expose seller phone/email in public endpoints
  - Deny contact access after subscription expires
- [ ] **AI Ownership**:
  - Enforce ownership checks on all AI endpoints
  - Validate AI responses before saving
  - Never auto-approve based on AI results

---

### Phase 4: Missing Features from Requirements

#### 4.1 OTP Verification (Req 3)
- [ ] Add OTP generation endpoint
- [ ] Add OTP verification endpoint
- [ ] Store OTP with expiry in database
- [ ] Set `User.is_verified = True` on successful verification

#### 4.2 Rate Limiting (Req 23)
- [ ] Implement using `slowapi` or middleware
- [ ] Apply `LOGIN_RATE_LIMIT` to auth endpoints
- [ ] Apply `API_RATE_LIMIT` to all endpoints
- [ ] Read from config settings

#### 4.3 Scheduled Monthly Billing (Req 10)
- [ ] Implement APScheduler background job
- [ ] Integrate with FastAPI `lifespan`
- [ ] Idempotent monthly deductions
- [ ] Track due dates
- [ ] Expire listings when balance exhausted
- [ ] Preserve records (soft delete)

#### 4.4 Webhook Reconciliation (Req 20)
- [ ] Handle `payment.captured` event
- [ ] Handle `payment.failed` event
- [ ] Handle `refund.processed` event
- [ ] Handle `refund.failed` event
- [ ] Verify `X-Razorpay-Signature` on all webhooks
- [ ] Implement idempotency

#### 4.5 Complete Admin APIs (Req 21)
- [ ] Review vehicle documents
- [ ] Review AI verification results
- [ ] Verify/reject documents
- [ ] Request corrections from sellers
- [ ] View payment transactions
- [ ] View seller balances
- [ ] View monthly deductions
- [ ] Review sold vehicles & refunds
- [ ] Monitor buyer subscriptions
- [ ] Review flagged activities
- [ ] View audit logs (record all admin actions)

#### 4.6 Email & Notifications (Req 22)
- [ ] Add `aiosmtplib` email delivery (optional)
- [ ] Send notifications for all required events:
  - Seller registration
  - Vehicle submission
  - Verification results
  - Approval/rejection
  - Payment success/failure
  - Monthly reminders
  - Low-balance warning
  - Expiry
  - Subscription activation/expiry
  - Sold confirmation
  - Refund status

#### 4.7 Search & Comparison (Reqs 8, 16)
- [ ] Add `variant` filter to search
- [ ] Add condition filters
- [ ] Support vehicle comparison persistence
- [ ] Add comparison retrieval endpoint

#### 4.8 Complete AI Features (Req 17)
- [ ] Document classification
- [ ] Seller vs OCR comparison
- [ ] Readability assessment
- [ ] Suspicious document detection
- [ ] Natural-language vehicle search

---

### Phase 5: Code Quality & Cleanup

#### 5.1 Remove Interview Comment Blocks
- [ ] Remove massive `# Interview Explanation` blocks from `app/`
- [ ] Remove massive comment blocks from `tests/`
- [ ] Keep concise, relevant comments only

#### 5.2 Eliminate Duplicate Endpoints
- [ ] Audit all routers for duplicates
- [ ] Keep ONE canonical implementation per domain
- [ ] Remove or consolidate competing endpoints

#### 5.3 Financial Record Preservation
- [ ] Replace `ondelete="CASCADE"` with retention for:
  - Financial records
  - Sold vehicle records
  - Refund records
  - Payment transactions
  - Audit logs
- [ ] Implement soft-delete where appropriate

---

### Phase 6: Razorpay Integration (Code-Only)

#### 6.1 Environment Configuration
- [ ] Remove any hardcoded keys
- [ ] Read all keys from settings:
  - `RAZORPAY_KEY_ID`
  - `RAZORPAY_KEY_SECRET`
  - `RAZORPAY_WEBHOOK_SECRET`
- [ ] Keep placeholders in `.env.example`

#### 6.2 Payment Operations (Mockable)
- [ ] Order creation: `order.create()`
- [ ] Payment fetch: `payment.fetch()`
- [ ] Refund: `payment.refund()`
- [ ] HMAC signature verification
- [ ] Webhook signature verification
- [ ] All testable with mocks

---

### Phase 7: Testing

#### 7.1 Fix Test Infrastructure
- [ ] Update `tests/conftest.py` for SQLite compatibility
- [ ] Mock all Razorpay calls
- [ ] Mock SMTP/email calls
- [ ] Mock AI external calls
- [ ] Use test HMAC secrets in fixtures

#### 7.2 Test Coverage
- [ ] Registration/login/OTP/logout
- [ ] Password reset
- [ ] RBAC & admin security
- [ ] Vehicle lifecycle
- [ ] Private document protection
- [ ] Razorpay operations (mocked)
- [ ] Monthly deductions & idempotency
- [ ] Balance exhaustion expiry
- [ ] 5-seller limit & 7-day expiry
- [ ] Sold closure & refunds
- [ ] AI ownership & validation
- [ ] Natural-language search
- [ ] Admin audit logs
- [ ] Alembic migration compatibility

#### 7.3 Test Execution
- [ ] Run `pytest` on SQLite (100% pass)
- [ ] Run `alembic upgrade head` on SQLite
- [ ] Run `alembic upgrade head` on PostgreSQL (if available)

---

### Phase 8: Documentation

#### 8.1 Update Documentation Files
- [ ] `backend/README.md` - Setup instructions for SQLite/PostgreSQL
- [ ] `backend/.env.example` - All required environment variables
- [ ] `BACKEND_IMPLEMENTATION_PLAN.md` - Current plan
- [ ] `BACKEND_REQUIREMENTS_TRACKER.md` - Accurate status

---

## EXECUTION ORDER

### Week 1: Critical Infrastructure
1. Database portability fixes
2. Remove duplicate `get_db()`
3. Fix JSON serialization
4. Fix lifespan
5. Update pytest config

### Week 2: Model/Schema Alignment
1. Fix all ORM attribute mismatches
2. Update service layer to use correct attributes
3. Test all CRUD operations

### Week 3: Security Fixes
1. Block admin registration
2. Implement token revocation
3. Payment security & idempotency
4. Contact privacy enforcement
5. AI ownership checks

### Week 4: Missing Features
1. OTP verification
2. Rate limiting
3. Scheduled monthly billing
4. Webhook handling
5. Admin APIs

### Week 5: Testing & Documentation
1. Fix all tests
2. Achieve 100% test pass rate
3. Update documentation
4. Final verification

---

## SUCCESS CRITERIA

- [x] Full pytest suite passes on SQLite (`387 passed, 1 skipped`, 85% coverage)
- [x] Alembic migrations work cleanly on SQLite and live PostgreSQL 16.15 (`a2eab18b1c63` → `b4c8e91f2a70`)
- [x] All 25 requirements implemented and mapped
- [x] No hardcoded Razorpay keys (live sandbox verified via env config)
- [x] All Razorpay calls mockable (offline unit suite) + live test-mode API verified
- [x] No JSON serialization errors (`jsonable_encoder` in response helpers)
- [x] Service & test cleanup completed without breaking existing docstrings
- [x] Canonical endpoints verified across 14 routers (87 paths / 94 operations)
- [x] Security vulnerabilities fixed (admin registration block, JWT revocation, document ACL, HMAC signatures, privacy)
- [x] Documentation updated (`backend/README.md`, `backend/.env.example`, tracker & summaries)

---

## NOTES

This refactoring addresses systemic issues that accumulated across multiple phases. The key is to:
1. Fix infrastructure first (database, routing, serialization)
2. Align models/schemas/services
3. Close security holes
4. Add missing features
5. Clean up code quality
6. Ensure everything is testable offline

The result will be a production-ready backend that works seamlessly on both SQLite (dev/test) and PostgreSQL (production).
