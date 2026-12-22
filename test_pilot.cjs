const assert=require('node:assert/strict')
const check=require('./pilot.js')
for(const s of ['https://buy.stripe.com/Ab123','https://www.paypal.com/ncp/payment/AB123'])assert.equal(check(s),s)
for(const s of [null,42,'','http://buy.stripe.com/abc','https://buy.stripe.com/test_abc','https://www.paypal.com/ncp/payment/ABC?next=here','https://buy.stripe.com.evil.example/a','https://user@buy.stripe.com/abc','https://buy.stripe.com/abc\n','javascript:alert(1)'])assert.equal(check(s),null)
