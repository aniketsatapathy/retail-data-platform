# Business insights

From 99,441 orders placed between September 2016 and October 2018. The queries behind every number are in `docs/sql_library.md`.

## In short

Growth has stopped, customers rarely return, and late delivery goes with very poor reviews. Delivery is the first thing to fix, starting with Rio de Janeiro.

## Findings and recommendations

### 1. Growth has flattened
GMV has stayed between about 1.0 and 1.2 million BRL a month since January 2018. Year-on-year growth fell from 181% in April to 50% in August.

**Recommendation:** plan on flat sales until something changes. Track the monthly figure beside year-on-year growth, which hides the plateau.

### 2. Customers do not come back
Only 3.12% of people ordered more than once.

**Recommendation:** test a second-order offer on a small group, with a control group. *Limit: the data covers about two years, so slow repeat buyers may be missed.*

### 3. Late delivery goes with poor reviews
Orders on time score 4.29 out of 5. More than a week late, they score 1.70. The late rate reached 19.0% in March 2018.

**Recommendation:** warn customers as soon as a delay is likely, because scores drop from the first late days. *Limit: this is a link, not proof of cause.*

### 4. Start with Rio de Janeiro
Maranhão has the highest late rate among states with at least 500 deliveries (17.4%), but only 125 late orders. Rio de Janeiro has 12.1% and 1,495 late orders.

**Recommendation:** review carriers for Rio first. Rio also buys 13.4% of item sales and sells only 6.2%, so local sellers could shorten the distance.

### 5. The delivery promise is very cautious
Customers are promised 24.4 days on average and wait 12.6.

**Recommendation:** test a shorter promise in São Paulo. *Trade-off: more orders would count as late.*

### 6. Sales depend on a group of sellers, not on one
The top tenth of sellers makes 67.6% of item sales. The largest single seller makes 1.69%.

**Recommendation:** give the top 310 sellers dedicated support, and watch when any of them slows down.

## What this data cannot tell us

- **Profit.** There are no costs, commissions or refunds.
- **Marketing.** There is no traffic or campaign data, so we cannot say why customers came.
- **Products that never sold.** Only products with a sale are in the files.
- **Today.** The data ends in 2018.
