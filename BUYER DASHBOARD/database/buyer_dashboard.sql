CREATE DATABASE agricyle_db;
USE agricyle_db;

-- Buyer Table
CREATE TABLE buyers (
    buyer_id INT AUTO_INCREMENT PRIMARY KEY,
    buyer_name VARCHAR(100),
    email VARCHAR(100),
    phone VARCHAR(15),
    city VARCHAR(50),
    password VARCHAR(100)
);

-- Waste Table
CREATE TABLE waste (
    waste_id INT AUTO_INCREMENT PRIMARY KEY,
    waste_name VARCHAR(100),
    price DECIMAL(10,2),
    quantity INT,
    city VARCHAR(50),
    distance INT,
    description TEXT,
    image_url TEXT,
    status VARCHAR(30)
);

-- Requests Table
CREATE TABLE requests (
    request_id INT AUTO_INCREMENT PRIMARY KEY,
    buyer_id INT,
    waste_id INT,
    request_quantity INT,
    request_status VARCHAR(30),
    FOREIGN KEY (buyer_id) REFERENCES buyers(buyer_id),
    FOREIGN KEY (waste_id) REFERENCES waste(waste_id)
);

-- Orders Table
CREATE TABLE orders (
    order_id INT AUTO_INCREMENT PRIMARY KEY,
    buyer_id INT,
    waste_id INT,
    order_quantity INT,
    total_price DECIMAL(10,2),
    order_status VARCHAR(30),
    FOREIGN KEY (buyer_id) REFERENCES buyers(buyer_id),
    FOREIGN KEY (waste_id) REFERENCES waste(waste_id)
);

-- Buyer Data
INSERT INTO buyers
(buyer_name,email,phone,city,password)
VALUES
('Green Earth','green@gmail.com','9876543210',
'Pune','green123');

-- Waste Data
INSERT INTO waste
(waste_name,price,quantity,city,distance,
description,image_url,status)
VALUES
('Rice Straw',4,500,'Pune',8,
'Good quality rice straw',
'https://images.unsplash.com/photo-1500382017468-9049fed747ef?w=600',
'Available'),

('Corn Stalks',3,300,'Nashik',14,
'Dry corn stalks',
'https://images.unsplash.com/photo-1500937386664-56d1dfef3854?w=600',
'Available'),

('Rice Husk',5,400,'Pune',20,
'Organic rice husk',
'https://images.unsplash.com/photo-1472396961693-142e6e269027?w=600',
'Available');

-- Requests Data
INSERT INTO requests
(buyer_id,waste_id,request_quantity,request_status)
VALUES
(1,1,100,'Pending'),
(1,2,50,'Approved'),
(1,3,80,'Pending');

-- Orders Data
INSERT INTO orders
(buyer_id,waste_id,order_quantity,total_price,order_status)
VALUES
(1,1,100,400,'In Progress'),
(1,2,50,150,'Delivered');