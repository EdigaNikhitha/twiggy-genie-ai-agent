# Twiggy Genie Architecture

## Architecture
User → Genie AI Agent → MCP Server → Commerce API → Dataset

## Backend
- Python
- FastAPI
- MCP Streamable HTTP
- JSON restaurant and dish dataset

## Data Model
- User: token, diet, allergens, city, budget
- Restaurant: ID, name, city, cuisine, availability
- Dish: ID, restaurant ID, name, price, diet type, allergens
- Cart: user ID, dish ID, quantity
- Order: user ID, items, total, status

## Trade-offs
- JSON dataset used instead of database for rapid prototyping.
- In-memory storage used for carts and orders.
- FastAPI used for REST endpoints and backend integration.

## AI Usage
AI tools assisted with coding, debugging, documentation, and project planning.
