// Opens the official quiz site and saves the questions its page loads. Usage: node quiz.js out.json
const { chromium } = require('playwright')
const fs = require('fs')
;(async () => {
  const proxy = process.env.HTTPS_PROXY ? { server: process.env.HTTPS_PROXY } : undefined
  const browser = await chromium.launch({ proxy })
  const page = await browser.newPage()
  const quizzes = {}
  page.on('response', async r => {
    if (!r.url().includes('values:batchGet')) return
    for (const v of (await r.json()).valueRanges || [])
      if ((v.values || []).length > 5) quizzes[v.range.split('!')[0].replace(/'/g, '')] = v.values
  })
  await page.goto('https://quiz.bloodontheclocktower.com/', { waitUntil: 'networkidle', timeout: 60000 })
  await browser.close()
  fs.writeFileSync(process.argv[2], JSON.stringify(quizzes))
})()
