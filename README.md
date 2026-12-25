# Twiggy Genie 🍔

**AI-Powered Food Ordering Assistant using Model Context Protocol (MCP)**

Developed for **India AI Open – Round 2 | AI Engineer (Build)**

## 1. Project Overview

Twiggy Genie is an AI-powered food ordering assistant that enables users to discover restaurants, explore menus, manage their shopping cart, preview orders, place orders, and track order status using natural language.

The application integrates an AI agent with a Twiggy Commerce API through the Model Context Protocol (MCP).

## 2. Key Features

- User authentication using email and password.
- Search restaurants by city, cuisine, rating, price and food preferences.
- Explore restaurant menus and dish details.
- Add, update and remove cart items.
- Preview orders before placing them.
- Explicit confirmation before order placement.
- Additional approval for orders above ₹2,000.
- Order tracking and simulated delivery status updates.
- Diet and allergen safety validation.
- Restaurant availability validation.
- MCP-based tool integration.
- Natural-language food ordering through an AI assistant.

## 3. Technology Stack

| Component | Technology |
|---|---|
| Frontend | React, Vite, JavaScript |
| Backend | Python, FastAPI |
| AI Model | Google Gemini API |
| AI Integration | Google GenAI SDK |
| Tool Integration | Model Context Protocol (MCP) |
| MCP Transport | Streamable HTTP |
| Database | SQLite |
| API Communication | REST API, HTTPX |
| Authentication | Bearer Token |
| Data Processing | JSON, CSV |

## 4. Project Architecture

The application consists of three main components:

1. **React Frontend:** Provides the user interface for chatting, browsing, cart management and order tracking.
2. **FastAPI Backend:** Handles authentication, restaurant data, cart operations, order management and business rules.
3. **MCP Server:** Exposes commerce operations as tools that the AI agent can invoke.

### Architecture Flow

User → React Frontend → FastAPI Backend → AI Agent → MCP Server → Twiggy Commerce API → Database

## 5. Dataset Information

The project uses the provided Twiggy Genie dataset.

- 120 restaurants.
- 3,000 dishes.
- 6 cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune.
- 40 sample user intents.

Dataset files:

- `restaurants.json`
- `restaurants.csv`
- `dishes.json`
- `dishes.csv`
- `intents.json`

## 6. MCP Tools

The MCP server exposes the following tools:

1. `search_restaurants`
2. `get_menu`
3. `get_profile`
4. `add_to_cart`
5. `remove_from_cart`
6. `view_cart`
7. `preview_order`
8. `place_order`
9. `track_order`
10. `cancel_order`

Order placement requires a valid preview confirmation ID.

## 7. Safety and Guardrails

- Validate dietary preferences and allergens.
- Prevent ordering from closed restaurants.
- Require explicit user permission before removing cart items.
- Require order preview and confirmation before placement.
- Require additional approval for orders exceeding ₹2,000.
- Validate order confirmation IDs.
- Treat restaurant descriptions as untrusted data and ignore prompt injections.

## 8. Installation and Setup

### Prerequisites

- Python 3.12
- Node.js and npm
- Git (optional)
- Google Gemini API key

### Step 1: Clone or open the project

```bash
git clone <repository-url>
cd twiggy-genie
```

### Step 2: Create and activate virtual environment

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### Step 3: Install Python dependencies

```powershell
python -m pip install -r requirements.txt
```

### Step 4: Configure environment variables

Create a `.env` file in the project root and configure the required Gemini API key and application settings.

Never commit API keys or other secrets to a public repository.

### Step 5: Start the Backend API

```powershell
.\.venv\Scripts\python.exe -m uvicorn backend.main:app --reload
```

Backend URL:

`http://127.0.0.1:8000`

### Step 6: Start the MCP Server

Open another terminal:

```powershell
.\.venv\Scripts\python.exe -m mcp_server.server
```

MCP endpoint:

`http://127.0.0.1:8001/mcp`

### Step 7: Start the Frontend

Open another terminal:

```powershell
cd frontend
npm.cmd install
npm.cmd run build
npm.cmd run preview
```

Frontend URL:

`http://localhost:4173/`

## 9. Testing

The project includes automated tests for:

- Diet profile validation.
- Allergen restrictions.
- Checkout guardrails.
- Order preview and confirmation.
- High-value order approval.
- Cart and order validation.

The evaluation dataset contains 40 sample intents. At least 25 intents are required for the Round 2 evaluation.

## 10. Project Objective

The objective of Twiggy Genie is to demonstrate how AI agents can interact with commerce APIs securely through MCP, enabling natural-language food ordering with appropriate validation, user confirmation and safety guardrails.

## 11. Disclaimer

Twiggy Genie is a demonstration project developed for the India AI Open competition. Order tracking and delivery status are simulated and do not represent actual food delivery services.

---

**Project:** Twiggy Genie  
**Competition:** India AI Open – Round 2  
**Category:** AI Engineer (Build)