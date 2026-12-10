# RetailOS System Architecture Overview

## Layered Backend Design

RetailOS follows a strict layered service architecture inside `backend/app`:

1. **API Layer (`app/api/v1/`)**: Versioned FastAPI routers with Pydantic v2 request/response validation, pagination, filtering, and RBAC permission guards.
2. **Service Layer (`app/services/`)**: Domain business logic, transactional boundaries, audit event emission, and cross-module orchestration (e.g., POS checkout atomically updating inventory, loyalty points, and financial settlement ledgers).
3. **Repository & Model Layer (`app/models/`, `app/repositories/`)**: SQLAlchemy 2.0 ORM definitions targeting PostgreSQL in production and SQLite (`aiosqlite`) in isolated CI/test runs.
4. **Analytics & ML Layer (`app/analytics/`, `app/ml/`)**: Deterministic statistical KPIs, cohort & ABC/XYZ analysis, plus Scikit-learn / NumPy / Pandas models for demand forecasting, churn & CLV prediction, product recommendations, price elasticity, and explainable fraud detection.
5. **Automation Engine (`app/automation/`)**: Event-driven triggers, scheduled rules, approval chains, notification dispatch, and execution audit logs.

## Frontend Design Philosophy

The React + TypeScript + Tailwind CSS frontend separates operational workspaces by user workflow:
- **Cashier POS Terminal**: High-contrast, keyboard-first scanning/search, live cart, multi-tender checkout, hold/resume, and receipt preview.
- **Operations Consoles**: Tabular inventory matrices, purchase order workflows, multi-branch stock transfers, and CRM profiles.
- **Executive & BI Workspaces**: Decision-grade Recharts visualizations, demand forecast overlays, fraud investigation queues, and exportable reports.
