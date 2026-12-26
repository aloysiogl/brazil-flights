// Saves the answers to the unfiltered queries, which every visit starts with,
// so opening the site does not have to wait for BigQuery.
const fs = require('fs')
const path = require('path')
const { runQuery } = require('../back-end/runQuery.js')
const { sqlQuery } = require('../back-end/sqlQueries.js')

const main = async () => {
    for (const name of ['flights', 'slider', 'airlines', 'types']) {
        const rows = await runQuery(sqlQuery(name, {}))
        const file = path.join(__dirname, '../back-end/defaults', `${name}.json`)
        fs.mkdirSync(path.dirname(file), { recursive: true })
        fs.writeFileSync(file, JSON.stringify(rows))
        console.log(name, rows.length)
    }
}

main()
