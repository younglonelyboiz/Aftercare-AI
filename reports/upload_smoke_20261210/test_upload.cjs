const {chromium}=require('../../frontend/node_modules/playwright');
const {expect}=require('../../frontend/node_modules/@playwright/test');
const fs=require('fs');
const dir='reports/upload_smoke_20261210';
(async()=>{
 const browser=await chromium.launch({headless:true});
 const page=await browser.newPage({viewport:{width:1440,height:1100}});
 const result={started:new Date().toISOString(),key:'smoke_upload_'+Date.now(),requests:[],errors:[]};
 let row;
 page.on('pageerror',e=>result.errors.push(e.message));
 page.on('response',r=>{if(r.url().includes('/admin/knowledge/'))result.requests.push({method:r.request().method(),path:new URL(r.url()).pathname,status:r.status()});});
 try{
  await page.goto('http://localhost:5173');
  await page.getByRole('button',{name:'Quản trị viên',exact:true}).click();
  await page.getByRole('button',{name:/Quản trị hệ thống/}).first().click();
  await page.getByRole('tab',{name:'Tài liệu tri thức',exact:true}).click();
  await expect(page.getByRole('heading',{name:'Tải tài liệu PDF'})).toBeVisible();
  await page.getByLabel('Khoá tài liệu',{exact:true}).fill(result.key);
  await page.getByLabel('Nhãn phiên bản',{exact:true}).fill('smoke-v1');
  await page.getByLabel(/Tên hiển thị khi trích dẫn/).fill('KIỂM THỬ UPLOAD — BYT trang 15 (1 trang)');
  await page.getByLabel('File PDF',{exact:true}).setInputFiles(dir+'/byt-trang-15-test-upload.pdf');
  await page.screenshot({path:dir+'/01-upload-form.png',fullPage:true});
  const responsePromise=page.waitForResponse(r=>r.request().method()==='POST'&&r.url().endsWith('/admin/knowledge/documents'));
  await page.getByRole('button',{name:'Tải lên và tạo vector',exact:true}).click();
  const response=await responsePromise;result.uploadStatus=response.status();result.document=await response.json();
  fs.writeFileSync(dir+'/result.json',JSON.stringify(result,null,2));
  if(response.status()!==202)throw Error('Upload status '+response.status());
  console.log('UPLOAD_ACCEPTED',result.document.ma,result.key);
  row=page.getByRole('row').filter({hasText:result.key});
  await expect(row).toBeVisible();
  await page.screenshot({path:dir+'/02-processing.png',fullPage:true});
  const started=Date.now();
  for(let i=0;i<200;i++){
   const status=await row.innerText();
   if(status.includes('Lỗi xử lý'))throw Error(status);
   if(await row.getByRole('button',{name:'Xem đoạn',exact:true}).count())break;
   if(i%10===0)console.log('PROCESSING_SECONDS',Math.round((Date.now()-started)/1000));
   await page.waitForTimeout(3000);
  }
  await expect(row.getByRole('button',{name:'Xem đoạn',exact:true})).toBeVisible();
  result.processingSeconds=(Date.now()-started)/1000;result.completedRow=await row.innerText();
  const chunksPromise=page.waitForResponse(r=>r.url().includes('/'+result.document.ma+'/chunks'));
  await row.getByRole('button',{name:'Xem đoạn',exact:true}).click();
  result.chunks=await (await chunksPromise).json();
  if(!Array.isArray(result.chunks)||!result.chunks.length)throw Error('No chunks');
  if(!result.chunks.every(c=>c.pdf_page===1&&c.content.length>0))throw Error('Invalid page/content');
  await page.locator('section[aria-label="Xem trước các đoạn"] details').first().locator('summary').click();
  await page.screenshot({path:dir+'/03-chunks.png',fullPage:true});
  result.status='passed';console.log('CHUNKS',result.chunks.length,'SECONDS',result.processingSeconds);
 }catch(e){result.status='failed';result.failure=e.message;console.log('FAILED',e.message);await page.screenshot({path:dir+'/error.png',fullPage:true});process.exitCode=1;}
 finally{
  if(row&&await row.getByRole('button',{name:'Ẩn',exact:true}).count()){
   await row.getByRole('button',{name:'Ẩn',exact:true}).click();
   await expect(row.getByRole('button',{name:'Hiện',exact:true})).toBeVisible();result.hiddenAfterTest=true;
   await page.screenshot({path:dir+'/04-hidden-after-test.png',fullPage:true});
  }
  result.finished=new Date().toISOString();fs.writeFileSync(dir+'/result.json',JSON.stringify(result,null,2));await browser.close();
 }
})();
