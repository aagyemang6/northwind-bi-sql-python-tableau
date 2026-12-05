"""Export the Northwind reporting view to a CSV file for Tableau Public.

Tableau Public cannot connect to SQL Server, so the public dashboard reads a
CSV file instead. This script builds that file without needing SQL Server:

1. It reads the INSERT statements in Microsoft's Northwind install script
   (instnwnd.sql, from github.com/microsoft/sql-server-samples, folder
   samples/databases/northwind-pubs). The script is only read as data,
   never executed.
2. It loads the rows into an in-memory SQLite database.
3. It runs the same query as sql/TableauDataSource.sql (the
   TableauReportingView): orders and order lines joined to customers,
   employees, products, categories and suppliers, with net sales per line.
4. It writes one row per order line to tableau/data/northwind_sales.csv.

Usage:
    python python/export_for_tableau_public.py path/to/instnwnd.sql

Only the standard library is used.
"""

import csv
import sqlite3
import sys
from datetime import datetime
from pathlib import Path

TABLES = ["Categories", "Customers", "Employees", "Order Details", "Orders", "Products", "Suppliers"]

# Column order for tables whose INSERT statements do not list their columns.
DEFAULT_COLUMNS = {
    "Customers": ["CustomerID", "CompanyName", "ContactName", "ContactTitle", "Address", "City",
                  "Region", "PostalCode", "Country", "Phone", "Fax"],
    "Order Details": ["OrderID", "ProductID", "UnitPrice", "Quantity", "Discount"],
}

# Dates in the script are month/day/year text (SET DATEFORMAT mdy).
DATE_COLUMNS = {"OrderDate", "RequiredDate", "ShippedDate", "BirthDate", "HireDate"}

OUTPUT = Path(__file__).resolve().parent.parent / "tableau" / "data" / "northwind_sales.csv"

# Same logic as sql/TableauDataSource.sql, written for SQLite.
REPORTING_QUERY = """
SELECT
    o.OrderID                                   AS "Order ID",
    o.OrderDate                                 AS "Order Date",
    o.RequiredDate                              AS "Required Date",
    o.ShippedDate                               AS "Shipped Date",
    o.Freight                                   AS "Freight",
    o.ShipCity                                  AS "Ship City",
    o.ShipCountry                               AS "Ship Country",
    c.CustomerID                                AS "Customer ID",
    c.CompanyName                               AS "Customer Name",
    c.City                                      AS "Customer City",
    c.Country                                   AS "Customer Country",
    e.EmployeeID                                AS "Employee ID",
    e.FirstName || ' ' || e.LastName            AS "Employee Name",
    e.Title                                     AS "Employee Title",
    p.ProductID                                 AS "Product ID",
    p.ProductName                               AS "Product Name",
    cat.CategoryName                            AS "Category",
    sup.CompanyName                             AS "Supplier Name",
    od.UnitPrice                                AS "Unit Price",
    od.Quantity                                 AS "Quantity",
    ROUND(od.Discount, 2)                       AS "Discount",
    ROUND(od.UnitPrice * od.Quantity * (1 - od.Discount), 2) AS "Net Sales"
FROM Orders o
INNER JOIN "Order Details" od ON o.OrderID = od.OrderID
LEFT JOIN Customers  c   ON o.CustomerID  = c.CustomerID
LEFT JOIN Employees  e   ON o.EmployeeID  = e.EmployeeID
LEFT JOIN Products   p   ON od.ProductID  = p.ProductID
LEFT JOIN Categories cat ON p.CategoryID  = cat.CategoryID
LEFT JOIN Suppliers  sup ON p.SupplierID  = sup.SupplierID
ORDER BY o.OrderID, p.ProductID
"""


class Parser:
    """Reads INSERT statements from the T-SQL script, one at a time."""

    def __init__(self, text):
        self.s = text
        self.i = 0

    def skip_space(self):
        while self.i < len(self.s) and self.s[self.i].isspace():
            self.i += 1

    def expect(self, ch):
        self.skip_space()
        if self.s[self.i] != ch:
            raise ValueError(f"expected {ch!r} at {self.i}, found {self.s[self.i:self.i + 40]!r}")
        self.i += 1

    def quoted_name(self):
        self.expect('"')
        end = self.s.index('"', self.i)
        name = self.s[self.i:end]
        self.i = end + 1
        return name

    def value(self):
        self.skip_space()
        s = self.s
        if s.startswith("N'", self.i):
            self.i += 1
        if s[self.i] == "'":
            self.i += 1
            out = []
            while True:
                j = s.index("'", self.i)
                out.append(s[self.i:j])
                if s.startswith("''", j):
                    out.append("'")
                    self.i = j + 2
                else:
                    self.i = j + 1
                    return "".join(out)
        j = self.i
        while j < len(s) and s[j] not in ",)":
            j += 1
        token = s[self.i:j].strip()
        self.i = j
        if token.upper() == "NULL":
            return None
        if token.lower().startswith("0x"):
            return None  # images (photos, pictures): not needed
        return float(token) if "." in token else int(token)

    def inserts(self):
        """Yields (table, columns or None, values) for every INSERT statement."""
        while True:
            start = self.s.find("INSERT ", self.i)
            if start == -1:
                return
            self.i = start + len("INSERT ")
            self.skip_space()
            if self.s.startswith("INTO", self.i):
                self.i += 4
            self.skip_space()
            if self.s[self.i] != '"':
                continue
            table = self.quoted_name()
            self.skip_space()
            columns = None
            if self.s[self.i] == "(":
                self.i += 1
                columns = []
                while True:
                    columns.append(self.quoted_name())
                    self.skip_space()
                    if self.s[self.i] == ")":
                        self.i += 1
                        break
                    self.expect(",")
            self.skip_space()
            if not self.s.startswith("VALUES", self.i):
                continue
            self.i += len("VALUES")
            self.expect("(")
            values = []
            while True:
                values.append(self.value())
                self.skip_space()
                if self.s[self.i] == ")":
                    self.i += 1
                    break
                self.expect(",")
            yield table, columns, values


def to_iso_date(text):
    return datetime.strptime(text.strip(), "%m/%d/%Y").date().isoformat() if text else None


def main():
    if len(sys.argv) != 2:
        sys.exit("usage: python export_for_tableau_public.py path/to/instnwnd.sql")
    script = Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace")

    db = sqlite3.connect(":memory:")
    created = {}
    counts = {}
    for table, columns, values in Parser(script).inserts():
        if table not in TABLES:
            continue
        columns = columns or DEFAULT_COLUMNS[table]
        if len(columns) != len(values):
            raise ValueError(f"{table}: {len(columns)} columns but {len(values)} values")
        values = [to_iso_date(v) if c in DATE_COLUMNS else v for c, v in zip(columns, values)]
        if table not in created:
            cols = ", ".join(f'"{c}"' for c in columns)
            db.execute(f'CREATE TABLE "{table}" ({cols})')
            created[table] = columns
        placeholders = ", ".join("?" for _ in columns)
        cols = ", ".join(f'"{c}"' for c in columns)
        db.execute(f'INSERT INTO "{table}" ({cols}) VALUES ({placeholders})', values)
        counts[table] = counts.get(table, 0) + 1

    missing = [t for t in TABLES if t not in counts]
    if missing:
        sys.exit(f"tables not found in the script: {missing}")
    for t in TABLES:
        print(f"{t:<14} {counts[t]:>5} rows")

    cursor = db.execute(REPORTING_QUERY)
    header = [d[0] for d in cursor.description]
    rows = cursor.fetchall()

    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    with OUTPUT.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)

    total = sum(r[header.index("Net Sales")] for r in rows)
    print(f"\nWrote {len(rows)} order lines to {OUTPUT}")
    print(f"Total net sales: ${total:,.2f}")


if __name__ == "__main__":
    main()
