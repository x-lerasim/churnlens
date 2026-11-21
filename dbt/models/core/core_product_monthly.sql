select
    client_id,
    month_start,
    tariff,
    modules_enabled,
    integrations_active
from {{ source('raw', 'product_monthly') }}
