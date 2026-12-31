"""
The fixed lists the graph is built from: places, languages, professions, health issues and goals.

Both scripts use this file. generate_users.py picks values from these lists, and
load_users.py stores every item as a node, even one that no user has picked yet.
"""

# (city, state, country, weight). A higher weight means more users live there.
# There are two cities called Aurangabad, in different states, so a city needs its state.
CITIES = [
    ("Mumbai", "Maharashtra", "India", 12),
    ("Pune", "Maharashtra", "India", 8),
    ("Nagpur", "Maharashtra", "India", 3),
    ("Aurangabad", "Maharashtra", "India", 2),
    ("Aurangabad", "Bihar", "India", 1),
    ("Patna", "Bihar", "India", 2),
    ("Delhi", "Delhi", "India", 10),
    ("Gurugram", "Haryana", "India", 4),
    ("Noida", "Uttar Pradesh", "India", 3),
    ("Lucknow", "Uttar Pradesh", "India", 4),
    ("Kanpur", "Uttar Pradesh", "India", 2),
    ("Jaipur", "Rajasthan", "India", 4),
    ("Chandigarh", "Chandigarh", "India", 2),
    ("Ludhiana", "Punjab", "India", 2),
    ("Ahmedabad", "Gujarat", "India", 5),
    ("Surat", "Gujarat", "India", 3),
    ("Indore", "Madhya Pradesh", "India", 3),
    ("Bhopal", "Madhya Pradesh", "India", 2),
    ("Bengaluru", "Karnataka", "India", 10),
    ("Mysuru", "Karnataka", "India", 2),
    ("Hyderabad", "Telangana", "India", 8),
    ("Chennai", "Tamil Nadu", "India", 7),
    ("Coimbatore", "Tamil Nadu", "India", 2),
    ("Kochi", "Kerala", "India", 3),
    ("Thiruvananthapuram", "Kerala", "India", 2),
    ("Kolkata", "West Bengal", "India", 6),
    ("Bhubaneswar", "Odisha", "India", 2),
    ("Guwahati", "Assam", "India", 2),
    ("Dubai", "Dubai", "United Arab Emirates", 2),
    ("London", "England", "United Kingdom", 1),
    ("Singapore", "Singapore", "Singapore", 1),
    ("Toronto", "Ontario", "Canada", 1),
]

# Country -> (calling code, two-letter code, digits after the calling code, possible first digits)
COUNTRIES = {
    "India": ("+91", "IN", 10, "6789"),
    "United Arab Emirates": ("+971", "AE", 9, "5"),
    "United Kingdom": ("+44", "GB", 10, "7"),
    "Singapore": ("+65", "SG", 8, "89"),
    "Canada": ("+1", "CA", 10, "4"),
}

# Language name -> language code. The locale joins it with the country code, e.g. "mr-IN".
LANGUAGES = {
    "Hindi": "hi", "English": "en", "Marathi": "mr", "Gujarati": "gu", "Tamil": "ta",
    "Telugu": "te", "Kannada": "kn", "Bengali": "bn", "Malayalam": "ml", "Punjabi": "pa",
    "Odia": "or", "Assamese": "as",
}  # fmt: skip

# The main local language of a state. In the other Indian states most users pick Hindi.
STATE_LANGUAGES = {
    "Maharashtra": "Marathi", "Gujarat": "Gujarati", "Tamil Nadu": "Tamil", "Telangana": "Telugu",
    "Karnataka": "Kannada", "West Bengal": "Bengali", "Kerala": "Malayalam", "Punjab": "Punjabi",
    "Odisha": "Odia", "Assam": "Assamese",
}  # fmt: skip

# Profession -> other names people use for it. A user has one profession, or none.
PROFESSIONS = {
    "Journalist": ["Reporter"],
    "Homemaker": ["Housewife"],
    "IT Professional": ["IT", "Software Engineer", "Developer"],
    "Product Manager": ["PM"],
    "HR": ["Human Resources"],
    "Business": ["Businessman", "Business Owner", "Entrepreneur"],
    "CA": ["Chartered Accountant"],
    "Lawyer": ["Advocate"],
    "Professor": ["Lecturer"],
    "Teacher": [],
    "Student": [],
    "Freelancer": [],
    "Other": [],
}

# What users who chose "Other" typed in themselves
OTHER_PROFESSIONS = ["Doctor", "Nurse", "Farmer", "Shop Owner", "Designer", "Retired", "Banker", "Chef"]

# Health issue -> (group, other names)
HEALTH_ISSUES = {
    "PCOD/PCOS": ("Hormonal", ["PCOD", "PCOS", "Polycystic ovary syndrome"]),
    "Thyroid": ("Hormonal", ["Hypothyroidism", "Thyroid problem"]),
    "Menopause Symptoms": ("Hormonal", ["Menopause"]),
    "Diabetes": ("Metabolic", ["Sugar", "Type 2 diabetes"]),
    "High Blood Pressure": ("Metabolic", ["BP", "Hypertension"]),
    "Obesity": ("Metabolic", ["Overweight"]),
    "Knee Pain": ("Joints", []),
    "Shoulder Pain": ("Joints", ["Frozen shoulder"]),
    "Arthritis": ("Joints", ["Joint pain"]),
    "Back Pain": ("Spine", ["Lower back pain"]),
    "Neck Pain": ("Spine", ["Cervical", "Cervical spondylosis"]),
    "Sciatica": ("Spine", []),
    "Stress": ("Mental Health", []),
    "Anxiety": ("Mental Health", []),
    "Insomnia": ("Mental Health", ["Sleep problems", "Trouble sleeping"]),
    "Acidity": ("Digestion", ["Gastric", "Acid reflux", "GERD"]),
    "Constipation": ("Digestion", []),
    "Asthma": ("Breathing", []),
    "Migraine": ("Nervous System", ["Headache"]),
}

# Health issues that often come together: having one makes the other more likely.
RELATED_HEALTH_ISSUES = [
    ("Obesity", "Knee Pain"),
    ("Obesity", "Diabetes"),
    ("Obesity", "PCOD/PCOS"),
    ("Thyroid", "Obesity"),
    ("Diabetes", "High Blood Pressure"),
    ("Back Pain", "Sciatica"),
    ("Neck Pain", "Shoulder Pain"),
    ("Stress", "Insomnia"),
    ("Stress", "Anxiety"),
    ("Stress", "Acidity"),
]

# Goal -> other names
GOALS = {
    "Weight Loss": ["Lose weight"],
    "Flexibility": [],
    "Stress Relief": ["Relaxation"],
    "Better Sleep": [],
    "Pain Relief": [],
    "Strength": [],
    "Hormonal Balance": [],
    "Overall Fitness": ["Fitness", "Stay fit"],
}

# A user with a health issue in this group often picks this goal
GOAL_FOR_GROUP = {
    "Metabolic": "Weight Loss",
    "Joints": "Pain Relief",
    "Spine": "Pain Relief",
    "Mental Health": "Stress Relief",
    "Hormonal": "Hormonal Balance",
}

FEMALE_NAMES = [
    "Aarti", "Ananya", "Anjali", "Asha", "Bhavna", "Deepa", "Divya", "Fatima", "Gayatri", "Isha",
    "Jyoti", "Kavita", "Kiran", "Lakshmi", "Meena", "Megha", "Neha", "Nisha", "Pooja", "Priya",
    "Rekha", "Ritu", "Sakshi", "Sana", "Shalini", "Shreya", "Simran", "Sneha", "Sunita", "Swati",
]  # fmt: skip
MALE_NAMES = [
    "Aakash", "Abhishek", "Aditya", "Amit", "Anil", "Arjun", "Deepak", "Faisal", "Gaurav", "Harish",
    "Imran", "Karan", "Manoj", "Mohit", "Nikhil", "Pradeep", "Rahul", "Rajesh", "Ravi", "Rohan",
    "Sachin", "Sanjay", "Sandeep", "Suresh", "Tarun", "Varun", "Vijay", "Vikram", "Vivek", "Yash",
]  # fmt: skip
SURNAMES = [
    "Agarwal", "Bhat", "Chatterjee", "Das", "Desai", "Gupta", "Iyer", "Jain", "Joshi", "Khan",
    "Kulkarni", "Kumar", "Menon", "Mishra", "Nair", "Patel", "Pillai", "Rao", "Reddy", "Shah",
    "Sharma", "Singh", "Sinha", "Thakur", "Verma", "Yadav",
]  # fmt: skip
