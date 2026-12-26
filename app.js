const express = require('express')
const path = require('path')
const url = require('url')

// Getting the correct port
const PORT = process.env.PORT || 3000;

// Create app and assign the files to be returned in the front end
const app = express();
app.use(express.static(__dirname + '/front-end'))

// Handle queries
const { runQuery } = require(__dirname + '/back-end/runQuery.js')
const { sqlQuery } = require(__dirname  + '/back-end/sqlQueries.js')

app.get('/query', async (request, response) => {
  const { name, ...filters } = url.parse(request.url, true).query
  let query
  try {
    query = sqlQuery(name, filters)
  } catch (error) {
    return response.status(400).json({ error: 'invalid query' })
  }

  try {
    const data = await runQuery(query)
    response.setHeader('Access-Control-Allow-Origin', '*')
    response.json(data)
  } catch (error) {
    console.error(error)
    response.status(500).json({ error: 'query failed' })
  }
});

app.listen(PORT, () => console.log(`Express server currently running on port ${PORT}`))