const TABLE = '`brazil-flights.routes.routes`'

const SELECTS = {
    flights: {
        select: `r.origin_airport,
        r.destination_airport,
        SUM(r.count) as count,
        SUM(r.duration) / SUM(r.count) as avg_duration,
        SUM(r.delay) / SUM(r.count) as avg_delay`,
        tail: 'GROUP BY r.origin_airport, r.destination_airport',
    },
    slider: {
        select: 'r.date, SUM(r.count) as count',
        tail: 'GROUP BY r.date',
    },
    airlines: {
        select: 'r.airline, SUM(r.count) as count',
        tail: 'GROUP BY r.airline ORDER BY count DESC LIMIT 10',
    },
    types: {
        select: 'r.type, SUM(r.count) as count',
        tail: 'GROUP BY r.type ORDER BY count DESC LIMIT 6',
    },
}

// Filters come from the public internet: they are validated here and only
// ever reach BigQuery as query parameters, never as part of the SQL text.
const parseList = (value, pattern) => {
    const list = JSON.parse(value || '[]')
    if (!Array.isArray(list) || list.length > 200) throw new Error('bad filter')
    const items = list.map(String)
    if (!items.every((item) => pattern.test(item))) throw new Error('bad filter')
    return items.sort()
}

const parseDate = (value) => {
    if (!value || value === 'null') return null
    if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) throw new Error('bad date')
    return value
}

const sqlQuery = (name, filters) => {
    if (!Object.prototype.hasOwnProperty.call(SELECTS, name))
        throw new Error('unknown query')

    const { startDate, endDate, airlines, types, states } = filters
    const where = ['1 = 1']
    const params = {}
    const paramTypes = {}
    const add = (clause, key, value, type) => {
        where.push(clause)
        params[key] = value
        paramTypes[key] = type
    }

    const start = parseDate(startDate)
    const end = parseDate(endDate)
    if (start) add('r.date >= CAST(@start AS DATE)', 'start', start, 'STRING')
    if (end) add('r.date <= CAST(@end AS DATE)', 'end', end, 'STRING')

    const airlineList = parseList(airlines, /^[A-Z0-9]{1,4}$/)
    if (airlineList.length)
        add('r.airline IN UNNEST(@airlines)', 'airlines', airlineList, ['STRING'])
    const typeList = parseList(types, /^\d$/).map(Number)
    if (typeList.length)
        add('r.type IN UNNEST(@types)', 'types', typeList, ['INT64'])
    const stateList = parseList(states, /^[A-Z]{2}$/)
    if (stateList.length)
        add(
            'r.origin_state IN UNNEST(@states) AND r.destination_state IN UNNEST(@states)',
            'states',
            stateList,
            ['STRING']
        )

    const { select, tail } = SELECTS[name]
    return {
        query: `SELECT ${select} FROM ${TABLE} r WHERE ${where.join(' AND ')} ${tail}`,
        params,
        types: paramTypes,
    }
}

module.exports = {
    sqlQuery,
}
