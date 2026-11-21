select
    ticket_id,
    client_id,
    created_at,
    category,
    priority,
    resolved_at,
    csat
from {{ source('raw', 'support_tickets') }}
