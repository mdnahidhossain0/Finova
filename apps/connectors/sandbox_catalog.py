"""Fictional listings served by the sandbox providers. Brands, stores and carriers are made up.

Prices are USD cents, like every Finova catalog price. Each entry:
(sku, title, brand, category, price_usd_minor, rating, delivery_days, details)
"""

LISTINGS = {
    "sandbox-volt": (
        ("VOLT-ASTER14", "Aster Book 14 laptop", "Aster", "electronics", 57900, 4.4, 2,
         {"cpu": "Ryzen 5 7530U", "ram": "16 GB", "storage": "512 GB SSD", "screen": "14 in FHD"}),
        ("VOLT-ORBIT13", "Orbit Air 13 laptop", "Orbit", "electronics", 48900, 4.1, 3,
         {"cpu": "Core i5-1235U", "ram": "8 GB", "storage": "256 GB SSD", "screen": "13.3 in FHD"}),
        ("VOLT-NIMBUS15", "Nimbus Pro 15 laptop", "Nimbus", "electronics", 89900, 4.7, 2,
         {"cpu": "Core i7-13700H", "ram": "16 GB", "storage": "1 TB SSD", "screen": "15.6 in QHD"}),
        ("VOLT-PULSE-BUDS", "Pulse wireless earbuds", "Pulse", "electronics", 3900, 4.2, 1, {"battery": "28 h"}),
        ("VOLT-ARC-PHONE", "Arc 5G phone 128 GB", "Arc", "electronics", 27900, 4.3, 2, {"ram": "8 GB", "storage": "128 GB"}),
    ),
    "sandbox-bazaarline": (
        ("BZL-ASTER14", "Aster Book 14 laptop", "Aster", "electronics", 55900, 4.4, 5,
         {"cpu": "Ryzen 5 7530U", "ram": "16 GB", "storage": "512 GB SSD", "screen": "14 in FHD"}),
        ("BZL-LUMEN14", "Lumen Slim 14 laptop", "Lumen", "electronics", 61500, 4.6, 2,
         {"cpu": "Core i5-1340P", "ram": "16 GB", "storage": "512 GB SSD", "screen": "14 in 2.2K"}),
        ("BZL-KESTREL15", "Kestrel 15 gaming laptop", "Kestrel", "electronics", 74900, 4.5, 4,
         {"cpu": "Ryzen 7 7735HS", "ram": "16 GB", "storage": "1 TB SSD", "gpu": "RTX 4050"}),
        ("BZL-DESK-LAMP", "Halo LED desk lamp", "Halo", "general", 2400, 4.0, 3, {}),
        ("BZL-BACKPACK", "Transit laptop backpack", "Transit", "general", 3500, 4.3, 2, {"fits": "up to 15.6 in"}),
    ),
    "sandbox-skyroute": (
        ("SKY-DAC-CXB-0800", "Dhaka to Cox's Bazar, 08:00", "Aurora Air", "travel", 4800, 4.2, None,
         {"from": "DAC", "to": "CXB", "duration": "1 h 05 m", "stops": "Non-stop"}),
        ("SKY-DAC-CXB-1430", "Dhaka to Cox's Bazar, 14:30", "Coastline Air", "travel", 4200, 3.9, None,
         {"from": "DAC", "to": "CXB", "duration": "1 h 10 m", "stops": "Non-stop"}),
        ("SKY-DAC-CGP-0930", "Dhaka to Chattogram, 09:30", "Aurora Air", "travel", 3900, 4.1, None,
         {"from": "DAC", "to": "CGP", "duration": "0 h 55 m", "stops": "Non-stop"}),
        ("SKY-DAC-KTM-1100", "Dhaka to Kathmandu, 11:00", "Himal Wings", "travel", 16900, 4.4, None,
         {"from": "DAC", "to": "KTM", "duration": "1 h 25 m", "stops": "Non-stop"}),
    ),
    "sandbox-staynest": (
        ("NEST-CXB-SEAVIEW", "Seaview Suites, Cox's Bazar (1 night)", "Seaview", "hotel", 6500, 4.5, None,
         {"city": "Cox's Bazar", "room": "Deluxe double", "breakfast": "Included"}),
        ("NEST-CXB-DUNE", "Dune House, Cox's Bazar (1 night)", "Dune House", "hotel", 3800, 4.0, None,
         {"city": "Cox's Bazar", "room": "Standard twin", "breakfast": "Not included"}),
        ("NEST-DAC-GULSHAN", "Lakeview Residence, Gulshan (1 night)", "Lakeview", "hotel", 8900, 4.6, None,
         {"city": "Dhaka", "room": "Studio apartment", "breakfast": "Included"}),
    ),
    "sandbox-tiffingo": (
        ("TFG-KACCHI", "Mutton kacchi biryani (full)", "Spice Lane", "food", 900, 4.6, 0,
         {"restaurant": "Spice Lane", "eta": "40 min"}),
        ("TFG-PIZZA-12", "Wood-fired margherita pizza, 12 in", "Forno Verde", "food", 1100, 4.4, 0,
         {"restaurant": "Forno Verde", "eta": "35 min"}),
        ("TFG-RAMEN", "Chicken shoyu ramen", "Noodle Yard", "food", 750, 4.2, 0,
         {"restaurant": "Noodle Yard", "eta": "30 min"}),
    ),
}


def listings_for(provider):
    for sku, title, brand, category, price, rating, delivery, details in LISTINGS.get(provider, ()):
        yield {
            "sku": sku, "title": title, "brand": brand, "category": category, "price_usd_minor": price,
            "rating": rating, "delivery_days": delivery, "details": details,
        }


def find_listing(provider, sku):
    return next((item for item in listings_for(provider) if item["sku"] == sku), None)
