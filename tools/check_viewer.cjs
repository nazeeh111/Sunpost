/* Exercise the delivered local file through Chrome's pipe. No web server required. */
const {chromium}=require('playwright');
const fs=require('node:fs'),path=require('node:path');
const {pathToFileURL}=require('node:url');
const assert=require('node:assert/strict');
const args=process.argv.slice(2),home=path.resolve(args[1]);
const url=pathToFileURL(path.resolve(args[0])).href;
async function main(){
  fs.mkdirSync(home,{recursive:true});
  const errors=[],unexpected=[],results={};
  const browser=await chromium.launch({headless:true,
    executablePath:process.env.CHROME_PATH||(process.platform==='darwin'?'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome':undefined),
    args:['--disable-background-networking','--no-first-run','--disable-sync']});
  try {
    const page=await browser.newPage({viewport:{width:1440,height:936},deviceScaleFactor:1,acceptDownloads:true});
    page.setDefaultTimeout(25000);
    page.on('pageerror',e=>errors.push(String(e)));
    page.on('console',m=>{if(m.type()==='error')errors.push(m.text())});
    await page.route(/^https?:/,route=>{unexpected.push(route.request().url());return route.abort()});
    await page.goto(url,{waitUntil:'load'});
    async function check(key,screen=true){
      await page.evaluate(()=>document.fonts.ready);
      await page.waitForTimeout(220);
      const state=await page.evaluate(()=>{
        const visible=e=>e.getClientRects().length>0&&e.getBoundingClientRect().width>0;
        let overflow=Array.from(document.querySelectorAll('button,h1,h2,p,span,output,dt,dd')).filter(visible)
            .filter(e=>e.clientWidth>1&&e.scrollWidth>e.clientWidth+2)
            .map(e=>e.textContent.slice(0,48));
        return {w:innerWidth,body:document.documentElement.scrollWidth,
                font:document.fonts.check('14px Inter'),overflow,
                head:document.querySelector('h1').innerText,
                readout:document.querySelector('#read').innerText,active:document.querySelector('nav [aria-pressed=true]').dataset.view,
                states:events.map(e=>e.state||'ok'),
                peak:events.map(e=>e.high)};
      });
      if(screen)await page.screenshot({path:path.join(home,key+'.png'),fullPage:true});
      results[key]=state;
      assert.ok(state.body<=state.w+1,JSON.stringify(state));
      assert.ok(state.font);
      assert.ok(state.head.length>0);
      if(state.overflow.length)console.warn(key,'overflow',state.overflow);
      fs.writeFileSync(path.join(home,'checks.json'),JSON.stringify(results,null,2));
    }
    await check('desktop');
    await page.click('#play');await page.waitForTimeout(580);await page.click('#play');
    const t=await page.evaluate(()=>Number(document.querySelector('#time').value));
    assert.notEqual(t,.5);
    await page.click('#next');await page.click('#prev');
    await page.evaluate(()=>jump(middle));
    await page.click('[data-mode=sky]');
    await check('overcast');
    await page.click('[data-mode=glare]');
    await check('glare',false);
    await page.click('#reset');
    await page.locator('#grid canvas').first().click();
    await check('film');
    assert.equal(results.film.active,'film');
    await page.keyboard.press('ArrowDown');
    await page.click('[data-view=location]');
    await check('location');
    await page.locator('#utc').fill('2027-06-21T00:00:00');
    await page.locator('#lat').fill('0');await page.locator('#lon').fill('0');
    await page.locator('#geo button[type=submit]').click();
    assert.equal(await page.evaluate(()=>events[0].state),'night');
    await page.click('#later');await page.click('#earlier');
    await page.click('[data-view=method]');await check('method');
    await page.click('[data-view=compare]');await page.evaluate(()=>jump(middle));
    for(const w of [1100,900,768,701,600,390,320]){
      await page.setViewportSize({width:w,height:850});
      await check('playback-'+w,[768,390].includes(w));
    }
    await page.setViewportSize({width:390,height:844});
    for(const v of ['location','film','method']){
      await page.click('[data-view='+v+']');await check('mobile-'+v);
    }
    assert.deepEqual(errors,[]);assert.deepEqual(unexpected,[]);
    console.log('Tested',Object.keys(results).length,'screens and states. No runtime errors or network requests.');
  }finally{await browser.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
