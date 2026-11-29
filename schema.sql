CREATE TABLE IF NOT EXISTS business_faqs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  question VARCHAR(255) NOT NULL,
  answer TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS products (
  id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(255) NOT NULL,
  price_inr INT NOT NULL,
  stock_count INT NOT NULL DEFAULT 10
);

CREATE TABLE IF NOT EXISTS orders (
  id INT AUTO_INCREMENT PRIMARY KEY,
  customer_phone VARCHAR(64) NOT NULL,
  item_name VARCHAR(255) NOT NULL,
  quantity INT NOT NULL DEFAULT 1,
  total_inr INT NOT NULL,
  status VARCHAR(32) DEFAULT 'Confirmed',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS bookings (
  id INT AUTO_INCREMENT PRIMARY KEY,
  customer_phone VARCHAR(64) NOT NULL,
  service_name VARCHAR(255) NOT NULL,
  slot_time VARCHAR(64) NOT NULL,
  status VARCHAR(32) DEFAULT 'Booked',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS chat_logs (
  id INT AUTO_INCREMENT PRIMARY KEY,
  customer_phone VARCHAR(64) NOT NULL,
  sender_role ENUM('customer', 'assistant') NOT NULL,
  message_text TEXT NOT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

INSERT INTO business_faqs (question, answer) VALUES
  ('Delivery charges', 'We offer free delivery on orders above ₹499. Standard delivery is ₹49.'),
  ('Working hours', 'Our assistant works 24/7; live support is available Mon–Sat, 9 AM to 7 PM.'),
  ('Return policy', 'Unused items can be returned or exchanged within 7 days of delivery.');

INSERT INTO products (name, price_inr, stock_count) VALUES
  ('Classic Studio Hoodie', 1299, 18),
  ('Minimal Desk Mat', 599, 25),
  ('Smart Bottle 750ml', 799, 12);
