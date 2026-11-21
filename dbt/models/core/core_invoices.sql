select
    invoice_id,
    client_id,
    period_start,
    tariff,
    amount_rub,
    due_date,
    paid_date,
    failed_attempts
from {{ source('raw', 'invoices') }}
