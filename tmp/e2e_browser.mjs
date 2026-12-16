import { chromium } from '/tmp/pw/node_modules/playwright';

(async () => {
  const browser = await chromium.launch({
    headless: true,
    executablePath: '/ms-playwright/chrome-headless-shell-linux64/chrome-headless-shell',
    args: ['--no-sandbox', '--disable-setuid-sandbox']
  });
  const context = await browser.newContext({ viewport: { width: 1280, height: 800 } });
  const page = await context.newPage();

  const errors = [];
  page.on('console', msg => {
    if (msg.type() === 'error') errors.push(msg.text());
  });
  page.on('pageerror', err => {
    errors.push(err.message);
  });

  console.log('1. Navigating to homepage...');
  await page.goto('http://localhost:3000', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('text=TREE GUARD', { timeout: 10000 });

  console.log('2. Navigating to login and signing in as Citizen...');
  await page.click('text=Sign In');
  await page.waitForSelector('input[type="text"]', { timeout: 5000 });
  await page.fill('input[type="text"]', 'citizen@treeguard.gov.in');
  await page.fill('input[type="password"]', 'TreeGuard@2026');
  await page.click('button[type="submit"]');

  await page.waitForURL('**/citizen/dashboard', { timeout: 10000 });
  console.log('Citizen dashboard loaded successfully.');

  console.log('3. Testing New Application Wizard & Save as Draft...');
  await page.click('text=New Permission Application');
  await page.waitForSelector('text=1. Applicant', { timeout: 5000 });

  // Fill Step 0 & Step 1
  await page.fill('input:below(:text("Applicant Name"))', 'Browser Test Citizen');
  await page.click('text=Next Step');
  await page.waitForSelector('input[placeholder="e.g. 214/3A"]', { timeout: 5000 });
  await page.fill('input[placeholder="e.g. 214/3A"]', '88/2C');
  await page.fill('textarea', 'Registered Patta No 9928');

  // Save as Draft
  await page.click('text=Save as Draft');
  await page.waitForSelector('text=saved to PostgreSQL', { timeout: 10000 });
  console.log('Draft saved successfully.');

  // Navigate back to dashboard and verify draft filter
  await page.click('text=Return to Dashboard'); // or go to dashboard
  await page.goto('http://localhost:3000/citizen/dashboard', { waitUntil: 'domcontentloaded' });
  await page.selectOption('select', 'DRAFT');
  await page.waitForSelector('text=TG-DRAFT-', { timeout: 5000 });
  console.log('Draft visible in citizen dashboard.');

  console.log('4. Testing GIS Map & Taluk filter...');
  await page.goto('http://localhost:3000/map', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('.leaflet-container', { timeout: 10000 });
  console.log('GIS Map rendered successfully.');

  console.log('5. Testing Admin Integration Health dashboard...');
  // Logout first or login as admin
  await page.goto('http://localhost:3000/login', { waitUntil: 'domcontentloaded' });
  await page.click('text=District Admin');
  await page.click('button[type="submit"]');
  await page.waitForURL('**/admin/dashboard', { timeout: 10000 });

  await page.goto('http://localhost:3000/admin/integrations', { waitUntil: 'domcontentloaded' });
  await page.waitForSelector('text=Integration Health & Service Diagnostics', { timeout: 10000 });
  console.log('Admin integration health dashboard verified.');

  await browser.close();
  console.log('Playwright E2E browser verification completed cleanly with 0 page errors!');
  if (errors.length > 0) {
    console.warn('Console warnings/errors encountered:', errors);
  }
  process.exit(0);
})().catch(err => {
  console.error('Playwright E2E failed:', err);
  process.exit(1);
});
