
# Twiggy Genie – System Architecture

## 1. Project Overview

Twiggy Genie is an AI-powered food ordering assistant developed for the India AI Open Round 2 challenge.

It allows users to discover restaurants, search dishes, manage their cart, preview orders, place orders, and track order status using natural language.

## 2. Technology Stack

- Frontend: React, Vite, JavaScript
- Backend: Python, FastAPI
- AI Model: Google Gemini API
- AI Integration: Google GenAI SDK
- Tool Integration: Model Context Protocol (MCP)
- Database: SQLite
- API Communication: REST API, HTTPX
- Authentication: Bearer Token

## 3. System Components

### Frontend

The React frontend provides the user interface for authentication, AI chat, restaurant browsing, cart management, and order tracking.

### Backend API

The FastAPI backend handles authentication, restaurant and dish data, cart operations, order management, and business validation.

### AI Agent

Google Gemini understands natural-language requests and determines which MCP tools are required to fulfil user requests.

### MCP Server

The MCP server exposes food-commerce operations as tools that the AI agent can invoke through the backend API.

### Database

SQLite stores application data, including users, restaurants, dishes, carts, and orders.

## 4. System Workflow

1. The user sends a food-ordering request through the React frontend.
2. The FastAPI backend receives the chat request.
3. Gemini AI interprets the request and selects the appropriate MCP tool.
4. The MCP server executes the requested operation through the backend API.
5. The backend validates the request and interacts with the SQLite database.
6. The result is returned to the AI agent.
7. The assistant responds to the user through the frontend.

## 5. Dataset

The project uses the provided Twiggy Genie dataset:

- 120 restaurants
- 3,000 dishes
- Restaurant and dish information available in JSON and CSV formats.

## 6. Main Data Entities

- Users: Authentication and user preferences.
- Restaurants: Restaurant information and availability.
- Dishes: Menu items, prices, and dietary information.
- Cart: Selected dishes and quantities.
- Orders: Order details, status, and confirmation information.

## 7. Safety and Validation

- Dietary preference and allergen validation.
- Restaurant availability checks.
- Cart validation.
- Order preview before placement.
- Explicit confirmation before placing orders.
- Additional approval for orders above ₹2,000.
- Order confirmation ID validation.

## 8. Design Decisions

- SQLite provides a lightweight database for the demonstration project.
- MCP separates AI tool interaction from commerce API operations.
- FastAPI provides REST endpoints for frontend and MCP communication.
- Gemini handles natural-language understanding and tool selection.

## 9. Limitations

- Order tracking and delivery status are simulated.
- The application is a demonstration project and does not provide actual food delivery.
- Payment and delivery integrations can be expanded in future versions.
