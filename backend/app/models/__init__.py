"""SQLAlchemy ORM models for RetailOS."""

from app.models.catalog import (
    Barcode,
    Category,
    PriceHistory,
    Product,
    ProductBundleItem,
    ProductVariant,
)
from app.models.crm import (
    Customer,
    CustomerFeedback,
    LoyaltyPointLedger,
    LoyaltyProgram,
)
from app.models.identity import (
    AuditLog,
    Organization,
    Permission,
    Role,
    RolePermission,
    User,
    UserSession,
)
from app.models.inventory import (
    InventoryBalance,
    InventoryReconciliation,
    ReconciliationLine,
    StockBatch,
    StockMovement,
    StockTransfer,
    StockTransferItem,
    Warehouse,
)
from app.models.pos import (
    CashRegister,
    POSOrder,
    POSOrderItem,
    POSPayment,
    RegisterSession,
)
from app.models.procurement import (
    GoodsReceipt,
    PurchaseOrder,
    PurchaseOrderItem,
    Supplier,
    SupplierPayment,
    SupplierQuotation,
)
from app.models.sales import (
    ReturnRequest,
    ReturnRequestItem,
    SalesOrder,
    SalesOrderItem,
)
from app.models.store import (
    BranchMetricSnapshot,
    BranchStaffAssignment,
    Region,
    StoreBranch,
)

__all__ = [
    "AuditLog",
    "Barcode",
    "BranchMetricSnapshot",
    "BranchStaffAssignment",
    "CashRegister",
    "Category",
    "Customer",
    "CustomerFeedback",
    "GoodsReceipt",
    "InventoryBalance",
    "InventoryReconciliation",
    "LoyaltyPointLedger",
    "LoyaltyProgram",
    "Organization",
    "POSOrder",
    "POSOrderItem",
    "POSPayment",
    "Permission",
    "PriceHistory",
    "Product",
    "ProductBundleItem",
    "ProductVariant",
    "PurchaseOrder",
    "PurchaseOrderItem",
    "ReconciliationLine",
    "Region",
    "RegisterSession",
    "ReturnRequest",
    "ReturnRequestItem",
    "Role",
    "RolePermission",
    "SalesOrder",
    "SalesOrderItem",
    "StockBatch",
    "StockMovement",
    "StockTransfer",
    "StockTransferItem",
    "StoreBranch",
    "Supplier",
    "SupplierPayment",
    "SupplierQuotation",
    "User",
    "UserSession",
    "Warehouse",
]
