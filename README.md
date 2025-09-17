# Payment Webhook Listener System

A secure FastAPI-based webhook listener system that accepts payment status updates from providers like PayPal or Razorpay.

## Features

- **Secure Webhook Processing**: Validates webhook authenticity via HMAC-SHA256 signature verification
- **Idempotency**: Prevents duplicate processing of the same event
- **Event Storage**: Persists payment events in PostgreSQL/SQLite database
- **Query API**: Retrieve historical payment events by payment ID
- **Error Handling**: Comprehensive error handling for various edge cases
- **Performance Optimized**: Database indexes for efficient querying

## Architecture

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│  Payment        │    │   FastAPI        │    │   Database      │
│  Provider       │───▶│   Webhook        │───▶│   (SQLite/      │
│  (Razorpay)     │    │   Listener       │    │   PostgreSQL)   │
└─────────────────┘    └──────────────────┘    └─────────────────┘
                              │
                              ▼
                       ┌──────────────────┐
                       │   Query API      │
                       │   /payments/     │
                       │   {id}/events    │
                       └──────────────────┘
```

## Quick Start

### Prerequisites

- Python 3.8+
- pip (Python package installer)

### Installation

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd webhook-listener-system
   ```

2. **Create a virtual environment**
   ```bash
   python -m venv webhook_env
   source webhook_env/bin/activate  # On Windows: webhook_env\Scripts\activate
   ```

3. **Install dependencies**
   ```bash
   pip install -r requirements.txt
   ```

4. **Create mock payloads directory**
   ```bash
   mkdir mock_payloads
   ```
   Copy the provided JSON files to the `mock_payloads/` directory.

5. **Run the application**
   ```bash
   python main.py
   ```
   
   Or using uvicorn directly:
   ```bash
   uvicorn main:app --host 0.0.0.0 --port 8000 --reload
   ```

The API will be available at `http://localhost:8000`

## API Documentation

Once the server is running, visit:
- **Interactive API docs**: http://localhost:8000/docs
- **ReDoc documentation**: http://localhost:8000/redoc

## Configuration

### Environment Variables

- `DATABASE_URL`: Database connection string (default: SQLite)
  - SQLite: `sqlite:///./webhook_payments.db`
  - PostgreSQL: `postgresql://user:password@localhost/dbname`

### Shared Secret

The application uses `test_secret` as the shared secret for webhook validation. This can be modified in the `SHARED_SECRET` constant in `main.py`.

## Usage Examples

### 1. Send a Webhook (Payment Authorized)

```bash
curl -X POST http://localhost:8000/webhook/payments \
  -H "Content-Type: application/json" \
  -H "X-Razorpay-Signature: TEST_SIGNATURE" \
  -d @mock_payloads/payment_authorized.json
```

**Expected Response:**
```json
{
  "message": "Webhook processed successfully",
  "event_id": "evt_auth_014",
  "payment_id": "pay_014",
  "event_type": "payment.authorized"
}
```

### 2. Send Multiple Events for Same Payment

```bash
# First event - payment authorized
curl -X POST http://localhost:8000/webhook/payments \
  -H "Content-Type: application/json" \
  -H "X-Razorpay-Signature: TEST_SIGNATURE" \
  -d @mock_payloads/payment_authorized.json

# Second event - payment captured (modify payment_captured.json to use pay_014)
curl -X POST http://localhost:8000/webhook/payments \
  -H "Content-Type: application/json" \
  -H "X-Razorpay-Signature: TEST_SIGNATURE" \
  -d @mock_payloads/payment_captured.json
```

### 3. Query Payment Events

```bash
curl http://localhost:8000/payments/pay_014/events
```

**Expected Response:**
```json
[
  {
    "event_type": "payment.authorized",
    "received_at": "2025-01-15T12:00:00.000Z"
  },
  {
    "event_type": "payment.captured",
    "received_at": "2025-01-15T12:01:23.000Z"
  }
]
```

## Testing Scenarios

### Valid Requests
- ✅ Valid payload with correct signature
- ✅ Duplicate event handling (idempotency)
- ✅ Multiple events for same payment

### Error Cases
- ❌ Missing signature → 403 Forbidden
- ❌ Invalid signature → 403 Forbidden  
- ❌ Invalid JSON → 400 Bad Request
- ❌ Missing required fields → 400 Bad Request

### Test Invalid Signature

```bash
curl -X POST http://localhost:8000/webhook/payments \
  -H "Content-Type: application/json" \
  -H "X-Razorpay-Signature: INVALID_SIGNATURE" \
  -d @mock_payloads/payment_authorized.json
```

**Expected Response:** `403 Forbidden`

### Test Invalid JSON

```bash
curl -X POST http://localhost:8000/webhook/payments \
  -H "Content-Type: application/json" \
  -H "X-Razorpay-Signature: TEST_SIGNATURE" \
  -d '{"invalid": json}'
```

**Expected Response:** `400 Bad Request`

## Database Schema

The application uses a single table `payment_events`:

| Column | Type | Description |
|--------|------|-------------|
| id | Integer | Primary key |
| event_id | String(255) | Unique event identifier |
| payment_id | String(255) | Payment identifier |
| event_type | String(100) | Type of payment event |
| payload | Text | Full JSON payload |
| received_at | DateTime | Timestamp when event was received |

### Indexes
- `event_id` (unique)
- `payment_id`
- `payment_id, received_at` (composite for efficient querying)

## Security Features

1. **HMAC-SHA256 Signature Verification**: Validates webhook authenticity
2. **Input Validation**: Comprehensive payload validation using Pydantic
3. **SQL Injection Protection**: Uses SQLAlchemy ORM with parameterized queries
4. **Error Information Leakage Prevention**: Sanitized error messages

## Performance Considerations

1. **Database Indexing**: Optimized indexes for fast queries
2. **Connection Pooling**: SQLAlchemy connection pooling
3. **Async Support**: FastAPI's async capabilities for high concurrency
4. **Efficient Queries**: Sorted queries with proper indexes

## Production Deployment

### Using PostgreSQL

1. Set up PostgreSQL database
2. Set environment variable:
   ```bash
   export DATABASE_URL="postgresql://user:password@localhost/webhook_db"
   ```

### Using Docker

Create a `Dockerfile`:
```dockerfile
FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
EXPOSE 8000
CMD ["uvicorn", "main:app", "--host", "0.0.0.0", "--port", "8000"]
```

### Health Monitoring

The application includes a health check endpoint:
```bash
curl http://localhost:8000/health
```

## Troubleshooting

### Common Issues

1. **Database connection errors**: Check DATABASE_URL format
2. **Port already in use**: Change port using `uvicorn main:app --port 8001`
3. **Signature validation failing**: Ensure correct signature header format

### Logs

The application logs important events. Run with log level info:
```bash
uvicorn main:app --log-level info
```

## Development

### Running Tests

```bash
# Install test dependencies
pip install pytest pytest-asyncio httpx

# Run tests
pytest tests/
```

### Code Quality

```bash
# Install development dependencies
pip install black isort flake8

# Format code
black main.py
isort main.py

# Check code quality
flake8 main.py
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests
5. Submit a pull request

## License

This project is licensed under the MIT License.