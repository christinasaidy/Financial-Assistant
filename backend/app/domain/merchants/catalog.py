"""The merchants whose logos the app shows (D078), from Christina's merchant catalogue (Fatourati-Merchant-Catalog.pdf,
2026-12-01), and her changes since (Carrefour, Atyab Farooj and Cafe Younes added, Barbar taken out). She checked that logo.dev finds each one by this exact name, so
the name is what the app looks the logo up with (img.logo.dev/name/...). A shop that is not in the catalogue keeps its
initial tile.
"""

MERCHANTS: tuple[str, ...] = (
    # Food & restaurants: Lebanese fast food and sandwiches
    "Zaatar w Zeit", "Malak Al Tawouk", "Atyab Farooj", "Sandwich W Noss", "Kababji", "Hawa Chicken",
    "Classic Burger Joint", "Shawarma W Noss", "Sandwich Abou Afif",
    # Diners and casual restaurants
    "Roadster Diner", "Crepaway", "Deek Duke", "Bartartine", "DIVVY", "Lakkis Farm", "Al Saniour", "Bou Melhem",
    "Batchig", "Mayrig",
    # Lebanese restaurants and grills
    "Em Sherif", "Em Sherif Café", "Em Sherif Sea Café", "Babel", "BeBabel", "Abd El Wahab", "Al Sultan Brahim",
    "Leila Min Lebnen", "Al Falamanki", "Diwan Beirut", "Liza Beirut", "Enab", "Mhanna", "Al Halabi", "Mounir",
    "Al Beiruti", "Tawlet", "T-Marbouta", "Loris", "Mezyan", "Raseef Beirut",
    # Bakeries, sweets and nuts
    "Wooden Bakery", "Moulin d'Or", "Chamsine Bakery", "Sea Sweet", "Al Baba Sweets", "Rafaat Hallab 1881",
    "L'Abeille d'Or", "Bohsali Sweets", "The Lebanese Bakery", "Ichkhanian Bakery", "Al Rifai", "Patchi",
    # International fast food and coffee
    "McDonald's", "KFC", "Burger King", "Hardee's", "Pizza Hut", "Domino's Pizza", "Subway", "Popeyes", "Dunkin'",
    "Starbucks", "Costa Coffee", "Cafe Younes", "Cinnabon", "Krispy Kreme", "Baskin-Robbins", "Häagen-Dazs", "Cold Stone Creamery",
    # Clothing & shopping: fashion in Lebanese retail directories
    "Zara", "Bershka", "Pull&Bear", "Stradivarius", "Massimo Dutti", "Mango", "Oysho", "Calzedonia", "Intimissimi",
    "Tezenis", "LC Waikiki", "Koton", "Jack & Jones", "Vero Moda", "La Senza", "La Vie en Rose", "Salsa Jeans",
    "Boggi Milano", "Rectangle Jaune", "Marie France",
    # International clothing
    "H&M", "American Eagle", "Aerie", "Levi's", "Gap", "Tommy Hilfiger", "Calvin Klein", "Ralph Lauren", "Lacoste",
    "Guess", "Diesel", "United Colors of Benetton", "OVS", "Reserved", "New Yorker", "Superdry", "SHEIN", "Uniqlo",
    # Sportswear, shoes and accessories
    "Mike Sport", "Decathlon", "Adidas", "Nike", "Puma", "New Balance", "Skechers", "Converse", "Vans",
    "Under Armour", "Reebok", "ASICS", "The North Face", "Timberland", "Crocs", "Birkenstock", "ALDO",
    "Steve Madden", "Parfois", "Sunglass Hut",
    # Lebanese retail, grocery and electronics
    "Spinneys Lebanon", "Carrefour", "Le Charcutier", "Fahed Supermarket", "Bou Khalil", "Happy", "Metro Superstore",
    "Tawfeer", "ABC Lebanon", "Maliks", "Khoury Home", "M2 Multimedia Megastore", "Feel22", "iSTYLE", "Sports 4 Ever",
    "Khan Al Saboun",
    # Subscriptions & everyday spending: TV, movies and sports
    "beIN SPORTS", "beIN CONNECT", "TOD", "Netflix", "Shahid", "OSN+", "Disney+", "Amazon Prime Video", "Apple TV+",
    "YouTube Premium", "Crunchyroll", "MUBI", "UFC Fight Pass", "NBA League Pass", "F1 TV", "DAZN",
    # Music and audio
    "Spotify", "YouTube Music", "Anghami", "Apple Music", "Deezer", "SoundCloud", "TIDAL", "Amazon Music", "Audible",
    # Delivery and rides
    "Toters", "noknok", "Uber", "Bolt", "inDrive", "Uber Eats", "Careem", "Talabat", "Deliveroo", "DoorDash", "Wolt",
    "Glovo",
    # Lebanese phone, internet and payments
    "Alfa Lebanon", "touch Lebanon", "Ogero", "IDM Lebanon", "Cyberia Lebanon", "Sodetel", "Whish Money",
    "OMT Lebanon",
    # Software, cloud and AI
    "ChatGPT", "Claude", "Google One", "iCloud+", "Microsoft 365", "Adobe Creative Cloud", "Canva", "Dropbox",
    "Notion", "Figma", "GitHub Copilot", "Google Workspace", "Zoom", "Grammarly", "Duolingo", "Coursera", "Udemy",
    "LinkedIn Premium",
    # Gaming, travel & online shopping: gaming and app purchases
    "PlayStation Store", "PlayStation Plus", "Xbox Game Pass", "Steam", "Epic Games Store", "Nintendo eShop",
    "Nintendo Switch Online", "Apple App Store", "Google Play", "Roblox", "Discord Nitro", "Twitch",
    # Travel and booking
    "Middle East Airlines", "Emirates", "Qatar Airways", "Turkish Airlines", "Pegasus Airlines", "Royal Jordanian",
    "Etihad Airways", "Air Arabia", "Lufthansa", "Aegean Airlines", "flydubai", "Booking.com", "Airbnb", "Expedia",
    "Agoda",
    # Online shopping and beauty
    "Amazon", "AliExpress", "Temu", "ASOS", "eBay", "Etsy", "iHerb", "Sephora", "MAC Cosmetics", "KIKO Milano",
    "NYX Professional Makeup", "The Body Shop", "L'Occitane", "Bath & Body Works", "Victoria's Secret",
)  # fmt: skip
