select
    client_id,
    churn_date,
    churn_reason
from {{ source('raw', 'churn_events') }}
