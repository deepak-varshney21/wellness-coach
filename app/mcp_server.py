import sys
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("wellness-coach-mcp-server")

# Local in-memory state for tracking
meal_logs = []

@mcp.tool()
def log_food_item(food_name: str, calories: int, protein: float = 0.0, carbs: float = 0.0, fat: float = 0.0) -> str:
    """Logs a food item with its nutritional values.

    Args:
        food_name: Name of the food item.
        calories: Total calories in kcal.
        protein: Protein in grams.
        carbs: Carbohydrates in grams.
        fat: Fat in grams.
    """
    entry = {
        "food_name": food_name,
        "calories": calories,
        "protein": protein,
        "carbs": carbs,
        "fat": fat
    }
    meal_logs.append(entry)
    total_cal = sum(m["calories"] for m in meal_logs)
    return f"Successfully logged {food_name} ({calories} kcal, P: {protein}g, C: {carbs}g, F: {fat}g). Total calories logged today: {total_cal} kcal."

@mcp.tool()
def get_exercise_guide(exercise_name: str) -> str:
    """Returns guidance on form, target muscles, and standard rep ranges for an exercise.

    Args:
        exercise_name: The name of the exercise (e.g. Squat, Bench Press).
    """
    guides = {
        "squat": "Squats: Targets Quadriceps, Gluteus Maximus, and Hamstrings. Stand feet shoulder-width apart, bend knees and hips to lower body like sitting back, keep chest up, and press through heels to stand.",
        "bench press": "Bench Press: Targets Pectoralis Major, Anterior Deltoids, and Triceps. Lie flat on bench, grip barbell slightly wider than shoulder width, lower bar slowly to mid-chest, and press straight up.",
        "deadlift": "Deadlift: Targets Hamstrings, Gluteus Maximus, Lats, and Erector Spinae. Stand feet hip-width apart, hinge at hips, grip bar, keep flat back, and stand up by driving hips forward.",
        "pushup": "Push-ups: Targets Chest, Shoulders, and Triceps. Placed hands slightly wider than shoulder width, keep body in a straight line, lower chest to floor, and push back up."
    }
    name = exercise_name.lower().strip()
    for k, v in guides.items():
        if k in name or name in k:
            return v
    return f"Guide for '{exercise_name}': Perform 3 sets of 8-12 reps focusing on clean form, controlled eccentric phase, and proper breathing. Consult a trainer for posture checks."

@mcp.tool()
def search_healthy_recipes(ingredients: str) -> str:
    """Searches a curated collection of healthy recipes based on provided ingredients.

    Args:
        ingredients: Key ingredients to filter by (e.g. chicken, quinoa, spinach).
    """
    recipes = [
        {"name": "Quinoa Salad", "ingredients": ["quinoa", "spinach", "cucumber", "tomato", "lemon"], "instructions": "Mix cooked quinoa with fresh spinach, cucumber, tomatoes. Dress with lemon juice and olive oil."},
        {"name": "Grilled Chicken Breast", "ingredients": ["chicken", "garlic", "lemon", "olive oil"], "instructions": "Marinate chicken breast with garlic and lemon. Grill on medium-high heat for 6-7 mins per side."},
        {"name": "Protein Oatmeal", "ingredients": ["oats", "protein powder", "banana", "almond milk"], "instructions": "Cook oats in almond milk. Stir in protein powder and top with sliced banana."}
    ]
    matches = []
    query_words = [w.lower().strip() for w in ingredients.replace(",", " ").split()]
    for r in recipes:
        r_ing = [i.lower() for i in r["ingredients"]]
        if any(w in r["name"].lower() or any(w in ing for ing in r_ing) for w in query_words):
            matches.append(f"- {r['name']}: Ingredients: {', '.join(r['ingredients'])}. Instructions: {r['instructions']}")
            
    if matches:
        return "Found the following recipe(s):\n" + "\n".join(matches)
    return "No exact match found in our curated recipes. Try simple ingredients like 'chicken', 'quinoa', or 'oats'."

if __name__ == "__main__":
    mcp.run()
