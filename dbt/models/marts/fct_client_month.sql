with activity as (
    select
        client_id,
        toStartOfMonth(event_date) as month_start,
        sum(d.logins) as logins,
        sum(d.bookings_created) as bookings_created,
        countIf(d.logins > 0) as days_with_logins,
        nullIf(maxIf(event_date, d.logins > 0), toDate(0)) as last_login_date
    from {{ ref('core_activity_daily') }} as d
    group by client_id, month_start
),
tickets as (
    select
        client_id,
        toDate(toStartOfMonth(created_at)) as month_start,
        count() as support_tickets
    from {{ ref('core_support_tickets') }}
    group by client_id, month_start
),
billing as (
    select
        client_id,
        toStartOfMonth(period_start) as month_start,
        sum(amount_rub) as invoiced_amount_rub
    from {{ ref('core_invoices') }}
    group by client_id, month_start
),
churn as (
    select
        client_id,
        toStartOfMonth(churn_date) as month_start,
        count() as churn_events
    from {{ ref('core_churn_events') }}
    group by client_id, month_start
)
select
    p.client_id as client_id,
    p.month_start as month_start,
    p.tariff as tariff,
    p.modules_enabled as modules_enabled,
    p.integrations_active as integrations_active,
    coalesce(a.logins, 0) as logins,
    coalesce(a.bookings_created, 0) as bookings_created,
    coalesce(a.days_with_logins, 0) as days_with_logins,
    a.last_login_date as last_login_date,
    coalesce(t.support_tickets, 0) as support_tickets,
    coalesce(b.invoiced_amount_rub, 0) as invoiced_amount_rub,
    toUInt8(coalesce(e.churn_events, 0) > 0) as churn_flag
from {{ ref('core_product_monthly') }} as p
left join activity as a on p.client_id = a.client_id and p.month_start = a.month_start
left join tickets as t on p.client_id = t.client_id and p.month_start = t.month_start
left join billing as b on p.client_id = b.client_id and p.month_start = b.month_start
left join churn as e on p.client_id = e.client_id and p.month_start = e.month_start
