const express = require('express')
const path = require('path')
const url = require('url')

// Getting the correct port
const PORT = process.env.PORT || 3000;

// Create app and assign the files to be returned in the front end
const app = express();
// The site's files and data rarely change, so browsers may keep them for a day.
app.use(express.static(__dirname + '/front-end', {
  maxAge: '1d',
  setHeaders: (response, file) => {
    // Served as plain JSON so that App Engine compresses the map files.
    if (file.endsWith('.geojson')) response.setHeader('Content-Type', 'application/json')
  },
}))

const isUnfiltered = (filters) =>
  Object.values(filters).every((value) => ['', 'null', '[]'].includes(value))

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

  response.setHeader('Access-Control-Allow-Origin', '*')
  const cacheControl = 'public, max-age=86400'
  if (isUnfiltered(filters)) {
    // Precomputed by scripts/snapshot_defaults.js
    response.setHeader('Cache-Control', cacheControl)
    return response.sendFile(`${__dirname}/back-end/defaults/${name}.json`, { cacheControl: false })
  }

  try {
    const data = await runQuery(query)
    response.setHeader('Cache-Control', cacheControl)
    response.json(data)
  } catch (error) {
    console.error(error)
    response.status(500).json({ error: 'query failed' })
  }
});

app.listen(PORT, () => console.log(`Express server currently running on port ${PORT}`))