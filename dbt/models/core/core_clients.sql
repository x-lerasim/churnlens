select
    client_id,
    signup_date,
    hotel_type,
    region,
    rooms_count,
    tariff_initial
from {{ source('raw', 'clients') }}
