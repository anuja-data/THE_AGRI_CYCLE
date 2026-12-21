CREATE DATABASE agricyle_db;

USE agricyle_db;

CREATE TABLE farmers (
    farmer_id INT AUTO_INCREMENT PRIMARY KEY,
    full_name VARCHAR(100) NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    phone VARCHAR(15),
    password VARCHAR(255) NOT NULL,
    location VARCHAR(150)
);

CREATE TABLE waste_listings (
    listing_id INT AUTO_INCREMENT PRIMARY KEY,
    farmer_id INT NOT NULL,
    waste_type VARCHAR(100) NOT NULL,
    quantity DECIMAL(10,2) NOT NULL,
    location VARCHAR(150),
    price DECIMAL(10,2),
    photo VARCHAR(255),
    available_date DATE,
    status ENUM('Active', 'Reserved', 'Completed', 'Rejected')
    DEFAULT 'Active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (farmer_id) REFERENCES farmers(farmer_id)
);

CREATE TABLE waste_requests (
    request_id INT AUTO_INCREMENT PRIMARY KEY,
    listing_id INT NOT NULL,
    buyer_name VARCHAR(100),
    requested_quantity DECIMAL(10,2),
    status ENUM('Pending', 'Accepted', 'Rejected', 'Completed')
    DEFAULT 'Pending',
    request_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,

    FOREIGN KEY (listing_id) REFERENCES waste_listings(listing_id)
);

INSERT INTO farmers (full_name, email, phone, password, location)
VALUES ('Ramesh Patil', 'ramesh@gmail.com', '9876543210', 'test123', 'Pune');
show tables;

INSERT INTO waste_listings
(farmer_id, waste_type, quantity, location, price, available_date, status)
VALUES
(1, 'Cotton Stalk', 500, 'Pune', 2500, '2026-12-21', 'Active'),
(1, 'Banana Waste', 200, 'Pune', 1500, '2026-12-21', 'Active'),
(1, 'Rice Straw', 300, 'Pune', 2000, '2026-12-21', 'Active');

INSERT INTO waste_requests
(listing_id, buyer_name, requested_quantity, status)
VALUES
(1, 'Rahul Sharma', 100, 'Pending'),
(2, 'Amit Kumar', 150, 'Completed'),
(3, 'Priya Patil', 200, 'Rejected');

SELECT * FROM farmers;
SELECT * FROM waste_listings;
SELECT * FROM waste_requests;

show databases;