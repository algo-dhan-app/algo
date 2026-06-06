#!/bin/bash

# Algo Trade Setup Script
# Color codes
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

echo -e "${BLUE}════════════════════════════════════════════════════${NC}"
echo -e "${BLUE}    🚀 ALGO TRADE - SETUP SCRIPT${NC}"
echo -e "${BLUE}════════════════════════════════════════════════════${NC}\n"

# Step 1: Check Python
echo -e "${YELLOW}[1/5] Checking Python installation...${NC}"
if command -v python3 &> /dev/null; then
    PYTHON_VERSION=$(python3 --version)
    echo -e "${GREEN}✅ $PYTHON_VERSION found${NC}"
else
    echo -e "${RED}❌ Python3 not found. Please install Python 3.8+${NC}"
    exit 1
fi

# Step 2: Install dependencies
echo -e "\n${YELLOW}[2/5] Installing Python dependencies...${NC}"
python3 -m pip install --upgrade pip > /dev/null 2>&1
python3 -m pip install -r requirements.txt

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✅ Dependencies installed${NC}"
else
    echo -e "${RED}❌ Error installing dependencies${NC}"
    exit 1
fi

# Step 3: Check MySQL
echo -e "\n${YELLOW}[3/5] Checking MySQL installation...${NC}"
if command -v mysql &> /dev/null; then
    MYSQL_VERSION=$(mysql --version)
    echo -e "${GREEN}✅ MySQL found${NC}"
else
    echo -e "${RED}❌ MySQL not found. Please install MySQL${NC}"
    echo -e "${YELLOW}Install with: brew install mysql (Mac) or apt install mysql-server (Linux)${NC}"
fi

# Step 4: Create database
echo -e "\n${YELLOW}[4/5] Setting up database...${NC}"
read -p "Enter MySQL root password: " db_password

mysql -u root -p"$db_password" < algo_database.sql 2>/dev/null

if [ $? -eq 0 ]; then
    echo -e "${GREEN}✅ Database created successfully${NC}"
else
    echo -e "${RED}❌ Error creating database${NC}"
    echo -e "${YELLOW}Make sure MySQL is running and credentials are correct${NC}"
fi

# Step 5: Update .env file
echo -e "\n${YELLOW}[5/5] Configuring environment...${NC}"

# Update .env with user's database password
sed -i.bak "s/DB_PASSWORD=your_password/DB_PASSWORD=$db_password/" .env

echo -e "${GREEN}✅ Environment configured${NC}"

# Final instructions
echo -e "\n${BLUE}════════════════════════════════════════════════════${NC}"
echo -e "${GREEN}✅ SETUP COMPLETE!${NC}"
echo -e "${BLUE}════════════════════════════════════════════════════${NC}\n"

echo -e "${YELLOW}Next steps:${NC}"
echo -e "1. Start the Flask server: ${BLUE}python3 app.py${NC}"
echo -e "2. Open dashboard: ${BLUE}http://localhost:5000${NC}"
echo -e "3. Login with: ${BLUE}trader1 / password123${NC}"
echo -e "\n${YELLOW}Test API:${NC}"
echo -e "python3 test_dhan.py${NC}"
echo -e "\n${YELLOW}API Key:${NC}"
echo -e "${BLUE}API Key: e97230e9${NC}"
echo -e "${BLUE}API Secret: 7f36c9de-e677-49d6-a7e5-9ab8304ecc58${NC}"
echo -e "\n${BLUE}════════════════════════════════════════════════════${NC}\n"
