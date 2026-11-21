with
    addDays(toDate('{{ var("data_through", "2026-12-31") }}'), 1) as observed_until,
    monthly_history as (
        select
            *,
            addMonths(month_start, 1) as snapshot_date,
            max(last_login_date) over (
                partition by client_id order by month_start
                rows between unbounded preceding and current row
            ) as last_observed_login
        from {{ ref('fct_client_month') }}
    ),
    churn as (
        select client_id, toNullable(churn_date) as churn_date
        from {{ ref('core_churn_events') }}
    )
select
    m.client_id as client_id,
    m.snapshot_date as snapshot_date,
    c.hotel_type as hotel_type,
    c.region as region,
    c.rooms_count as rooms_count,
    dateDiff('day', c.signup_date, m.snapshot_date) as tenure_days,
    m.tariff as tariff,
    m.modules_enabled as modules_enabled,
    m.integrations_active as integrations_active,
    m.logins as logins_prev_month,
    m.bookings_created as bookings_prev_month,
    m.days_with_logins as days_with_logins_prev_month,
    dateDiff('day', m.last_observed_login, m.snapshot_date) as days_since_last_login,
    m.support_tickets as support_tickets_prev_month,
    m.invoiced_amount_rub as invoiced_amount_rub_prev_month,
    if(
        addMonths(m.snapshot_date, 2) <= observed_until,
        toUInt8(ifNull(e.churn_date >= m.snapshot_date and e.churn_date < addMonths(m.snapshot_date, 2), 0)),
        cast(null as Nullable(UInt8))
    ) as target
from monthly_history as m
inner join {{ ref('core_clients') }} as c on m.client_id = c.client_id
left join churn as e on m.client_id = e.client_id
where m.snapshot_date <= observed_until
    and c.signup_date <= m.snapshot_date
    and (e.churn_date is null or e.churn_date >= m.snapshot_date)
