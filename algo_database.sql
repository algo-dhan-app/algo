-- Algo Trade Database Schema
-- Database: algo

-- Create Database
CREATE DATABASE IF NOT EXISTS algo;
USE algo;

-- Table 1: Users
CREATE TABLE IF NOT EXISTS users (
    id INT AUTO_INCREMENT PRIMARY KEY,
    username VARCHAR(50) UNIQUE NOT NULL,
    email VARCHAR(100) UNIQUE NOT NULL,
    password_hash VARCHAR(255) NOT NULL,
    api_key VARCHAR(255) UNIQUE,
    balance DECIMAL(15, 2) DEFAULT 0.00,
    status ENUM('active', 'inactive', 'suspended') DEFAULT 'active',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    last_login TIMESTAMP NULL,
    INDEX idx_username (username),
    INDEX idx_email (email),
    INDEX idx_api_key (api_key)
);

-- Table 2: Market Data
CREATE TABLE IF NOT EXISTS market_data (
    id INT AUTO_INCREMENT PRIMARY KEY,
    symbol VARCHAR(20) NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    open_price DECIMAL(10, 2),
    high_price DECIMAL(10, 2),
    low_price DECIMAL(10, 2),
    volume BIGINT,
    change_percent DECIMAL(5, 2),
    change_amount DECIMAL(10, 2),
    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    exchange VARCHAR(20),
    INDEX idx_symbol (symbol),
    INDEX idx_timestamp (timestamp),
    INDEX idx_symbol_timestamp (symbol, timestamp)
);

-- Table 3: Trading Orders (for future use)
CREATE TABLE IF NOT EXISTS orders (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    order_type ENUM('BUY', 'SELL') NOT NULL,
    quantity INT NOT NULL,
    price DECIMAL(10, 2) NOT NULL,
    status ENUM('pending', 'completed', 'cancelled', 'failed') DEFAULT 'pending',
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    completed_at TIMESTAMP NULL,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    INDEX idx_user_id (user_id),
    INDEX idx_symbol (symbol),
    INDEX idx_status (status)
);

-- Table 4: Portfolio (for future use)
CREATE TABLE IF NOT EXISTS portfolio (
    id INT AUTO_INCREMENT PRIMARY KEY,
    user_id INT NOT NULL,
    symbol VARCHAR(20) NOT NULL,
    quantity INT DEFAULT 0,
    average_price DECIMAL(10, 2),
    current_value DECIMAL(15, 2),
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    FOREIGN KEY (user_id) REFERENCES users(id) ON DELETE CASCADE,
    UNIQUE KEY unique_user_symbol (user_id, symbol),
    INDEX idx_user_id (user_id)
);

-- Insert Sample Users (4 users as requested)
INSERT INTO users (username, email, password_hash, balance) VALUES
('trader1', 'trader1@example.com', SHA2('password123', 256), 100000.00),
('trader2', 'trader2@example.com', SHA2('password123', 256), 50000.00),
('trader3', 'trader3@example.com', SHA2('password123', 256), 75000.00),
('trader4', 'trader4@example.com', SHA2('password123', 256), 120000.00);

-- Insert Sample Market Data
INSERT INTO market_data (symbol, price, open_price, high_price, low_price, volume, change_percent, exchange) VALUES
('RELIANCE', 2450.50, 2440.00, 2460.00, 2435.00, 5000000, 0.43, 'NSE'),
('INFY', 1450.25, 1445.00, 1455.00, 1440.00, 3000000, 0.36, 'NSE'),
('TCS', 3950.75, 3940.00, 3965.00, 3925.00, 2500000, 0.27, 'NSE'),
('WIPRO', 425.50, 420.00, 430.00, 415.00, 4000000, 1.31, 'NSE');

COMMIT;
