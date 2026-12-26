const { BigQuery } = require('@google-cloud/bigquery')

// Uses the App Engine service account; no key file needed.
const bigquery = new BigQuery({ projectId: 'brazil-flights' })

// The data is static, so answers are cached to spare the monthly free quota.
const cache = new Map()
const CACHE_ENTRIES = 200

const runQuery = async (options) => {
    const key = JSON.stringify(options)
    if (cache.has(key)) return cache.get(key)

    const [job] = await bigquery.createQueryJob({
        ...options,
        location: 'EU',
        // The whole table is far smaller than this.
        maximumBytesBilled: String(1024 ** 3),
    })
    const [rows] = await job.getQueryResults()

    cache.set(key, rows)
    if (cache.size > CACHE_ENTRIES) cache.delete(cache.keys().next().value)
    return rows
}

module.exports = {
    runQuery,
}
