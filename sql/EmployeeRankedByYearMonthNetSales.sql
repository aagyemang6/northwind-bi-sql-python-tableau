USE [Northwind]
GO

IF OBJECT_ID('dbo.EmployeeRankedByYearMonthNetSales', 'P') IS NOT NULL
    DROP PROCEDURE dbo.EmployeeRankedByYearMonthNetSales
GO

CREATE PROCEDURE dbo.EmployeeRankedByYearMonthNetSales
    @YM int,
    @MinNetSales decimal(10,2)
AS
BEGIN
    SET NOCOUNT ON;

    /*
    Calculates total net sales per employee for a specific Year-Month.
    Net Sales = UnitPrice * Quantity * (1 - Discount)
    
    Parameters:
    @YM: Integer in YYYYMM format (e.g. 199707)
    @MinNetSales: Minimum total net sales threshold
    */

    -- Reject a malformed @YM (such as 199713) with a clear message instead of an empty result.
    IF @YM IS NULL OR @YM % 100 NOT BETWEEN 1 AND 12 OR @YM / 100 NOT BETWEEN 1753 AND 9999
        THROW 50001, '@YM must be a year and month as YYYYMM, for example 199707.', 1;

    -- Turn @YM into a date range, so the filter compares OrderDate directly and can use an index on it.
    DECLARE @MonthStart date = DATEFROMPARTS(@YM / 100, @YM % 100, 1);
    DECLARE @NextMonthStart date = DATEADD(month, 1, @MonthStart);

    SELECT 
        @YM AS [YearMonth],
        e.EmployeeID,
        e.FirstName AS [Employee First Name],
        e.LastName AS [Employee Last Name],
        CAST(SUM(od.UnitPrice * od.Quantity * (1 - od.Discount)) AS decimal(10,2)) AS [Total NetSales],
        COUNT(DISTINCT o.OrderID) AS [Total count of orders linked to],
        RANK() OVER (ORDER BY SUM(od.UnitPrice * od.Quantity * (1 - od.Discount)) DESC) AS [Rank]
    FROM 
        dbo.Employees e
        INNER JOIN dbo.Orders o ON e.EmployeeID = o.EmployeeID
        INNER JOIN dbo.[Order Details] od ON o.OrderID = od.OrderID
    WHERE 
        -- Same month as before, without converting every OrderDate to text
        o.OrderDate >= @MonthStart
        AND o.OrderDate < @NextMonthStart
    GROUP BY 
        e.EmployeeID, 
        e.FirstName, 
        e.LastName
    HAVING 
        SUM(od.UnitPrice * od.Quantity * (1 - od.Discount)) >= @MinNetSales
    ORDER BY 
        [Rank] ASC,
        e.LastName ASC;

END
GO
