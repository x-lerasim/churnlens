select
    client_id,
    event_date,
    active_users,
    logins,
    bookings_created
from {{ source('raw', 'activity_daily') }}
