# Data dictionary (source files)

In the `raw` schema every column is text. "Planned type" is the type it gets in staging. "Distinct" counts different non-missing values.

## How the tables connect

```mermaid
erDiagram
    customers ||--|| orders : "places"
    orders ||--o{ order_items : "contains"
    orders ||--o{ order_payments : "is paid by"
    orders ||--o{ order_reviews : "is reviewed in"
    products ||--o{ order_items : "is sold as"
    sellers ||--o{ order_items : "sells"
    category_translation |o--o{ products : "names"
    geolocation }o..o{ customers : "zip prefix, not a true key"
    geolocation }o..o{ sellers : "zip prefix, not a true key"
```

`o{` means zero or more. `customers` to `orders` is one-to-one because Olist creates a customer record for every order.

## customers

One row = one customer record per order. 99,441 rows. Key: `customer_id`.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `customer_id` | Customer key **for one order**. New for every order | text | 0 | 99,441 |
| `customer_unique_id` | The real person | text | 0 | 96,096 |
| `customer_zip_code_prefix` | First 5 digits of the postcode | text | 0 | 14,994 |
| `customer_city` | City | text | 0 | 4,119 |
| `customer_state` | State code | text | 0 | 27 |

## geolocation

One row = one map point, with repeats. 1,000,163 rows. Key: none.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `geolocation_zip_code_prefix` | First 5 digits of the postcode | text | 0 | 19,015 |
| `geolocation_lat` | Latitude | numeric | 0 | 717,372 |
| `geolocation_lng` | Longitude | numeric | 0 | 717,615 |
| `geolocation_city` | City, spelling varies | text | 0 | 8,011 |
| `geolocation_state` | State code | text | 0 | 27 |

## order_items

One row = one unit of a product in an order. 112,650 rows. Key: `order_id` + `order_item_id`.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `order_id` | Order | text | 0 | 98,666 |
| `order_item_id` | Item number within the order: 1, 2, 3... | integer | 0 | 21 |
| `product_id` | Product | text | 0 | 32,951 |
| `seller_id` | Seller | text | 0 | 3,095 |
| `shipping_limit_date` | Deadline for the seller to hand over the item | timestamp | 0 | 93,318 |
| `price` | Item price, one unit | numeric(12,2) | 0 | 5,968 |
| `freight_value` | Freight charged for the item | numeric(12,2) | 0 | 6,999 |

## order_payments

One row = one payment made towards an order. 103,886 rows. Key: `order_id` + `payment_sequential`.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `order_id` | Order | text | 0 | 99,440 |
| `payment_sequential` | Payment number within the order | integer | 0 | 29 |
| `payment_type` | credit_card, boleto (payment slip), voucher, debit_card or not_defined | text | 0 | 5 |
| `payment_installments` | Number of installments | integer | 0 | 24 |
| `payment_value` | Amount paid | numeric(12,2) | 0 | 29,077 |

## order_reviews

One row = one review of one order. 99,224 rows. Key: `review_id` + `order_id`.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `review_id` | Review. **Not unique by itself** | text | 0 | 98,410 |
| `order_id` | Order | text | 0 | 98,673 |
| `review_score` | 1 to 5 | integer | 0 | 5 |
| `review_comment_title` | Optional title, Portuguese | text | 87,656 | 4,527 |
| `review_comment_message` | Optional comment, can contain line breaks | text | 58,247 | 36,159 |
| `review_creation_date` | When the survey was sent. 85 rows say 01:00, the rest midnight; the time carries no meaning | date | 0 | 636 |
| `review_answer_timestamp` | When the customer answered | timestamp | 0 | 98,248 |

## orders

One row = one order. 99,441 rows. Key: `order_id`.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `order_id` | Order | text | 0 | 99,441 |
| `customer_id` | Customer key **for one order**. New for every order | text | 0 | 99,441 |
| `order_status` | Status when the data was extracted | text | 0 | 8 |
| `order_purchase_timestamp` | When the customer ordered | timestamp | 0 | 98,875 |
| `order_approved_at` | Payment approved | timestamp | 160 | 90,733 |
| `order_delivered_carrier_date` | Handed to the carrier | timestamp | 1,783 | 81,018 |
| `order_delivered_customer_date` | Received by the customer | timestamp | 2,965 | 95,664 |
| `order_estimated_delivery_date` | Promised date, always midnight | date | 0 | 459 |

## products

One row = one product. 32,951 rows. Key: `product_id`.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `product_id` | Product | text | 0 | 32,951 |
| `product_category_name` | Category, Portuguese | text | 610 | 73 |
| `product_name_lenght` | Characters in the product name (source spelling) | integer | 610 | 66 |
| `product_description_lenght` | Characters in the description (source spelling) | integer | 610 | 2,960 |
| `product_photos_qty` | Number of photos | integer | 610 | 19 |
| `product_weight_g` | Weight, grams | integer | 2 | 2,204 |
| `product_length_cm` | Length, cm | integer | 2 | 99 |
| `product_height_cm` | Height, cm | integer | 2 | 102 |
| `product_width_cm` | Width, cm | integer | 2 | 95 |

## sellers

One row = one seller. 3,095 rows. Key: `seller_id`.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `seller_id` | Seller | text | 0 | 3,095 |
| `seller_zip_code_prefix` | First 5 digits of the postcode | text | 0 | 2,246 |
| `seller_city` | City | text | 0 | 611 |
| `seller_state` | State code | text | 0 | 23 |

## product_category_name_translation

One row = one category. 71 rows. Key: `product_category_name`.

| Column | Meaning | Planned type | Missing | Distinct |
|---|---|---|---|---|
| `product_category_name` | Category, Portuguese | text | 0 | 71 |
| `product_category_name_english` | Category, English | text | 0 | 71 |
