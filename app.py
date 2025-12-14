import os
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
import joblib
import pandas as pd
import numpy as np

app = Flask(__name__)
CORS(app)

# Load Model
MODEL_FILENAME = "agri_model.pkl"
try:
    data = joblib.load(MODEL_FILENAME)
    model = data['model']
    le_district = data['le_district']
    le_season = data['le_season']
    le_crop = data['le_crop']
    rainfall_norms = data['rainfall_norms']
    price_dict = data['price_dict']
    print("Model loaded successfully!")
except Exception as e:
    print(f"Error loading model: {e}")
    # We don't exit here so the web server still starts, 
    # but predictions will fail if model is missing.

# --- ROUTE TO SERVE FRONTEND ---
@app.route('/')
def home():
    # Serve index.html from the current directory
    return send_from_directory('.', 'index.html')

# --- ROUTE TO SERVE IMAGES/STATIC FILES ---
@app.route('/<path:filename>')
def serve_static(filename):
    return send_from_directory('.', filename)

# --- PREDICTION API ---
@app.route('/predict', methods=['POST'])
def predict():
    try:
        req = request.json
        district = req.get('district', '').strip().upper()
        crop = req.get('crop', '').strip()
        season = req.get('season', '').strip()
        area_acres = float(req.get('area', 0))
        rainfall_input_mm = float(req.get('rainfall', 0))

        # 1. Encode Inputs
        try:
            dist_enc = le_district.transform([district])[0]
        except ValueError:
            dist_enc = le_district.transform([le_district.classes_[0]])[0]

        try:
            crop_enc = le_crop.transform([crop])[0]
        except ValueError:
            return jsonify({'success': False, 'error': f"Crop '{crop}' not supported."})

        try:
            season_enc = le_season.transform([season])[0]
        except ValueError:
            season_enc = le_season.transform([le_season.classes_[0]])[0]

        # 2. Predict
        predicted_yield_ha = model.predict([[dist_enc, season_enc, crop_enc]])[0]

        # 3. Adjust for Rainfall
        normal_rain = rainfall_norms.get(district, 0)
        rain_factor = 1.0
        if normal_rain > 0:
            ratio = rainfall_input_mm / normal_rain
            if ratio < 0.5: rain_factor = 0.6
            elif ratio < 0.8: rain_factor = 0.8
            elif ratio > 1.5: rain_factor = 0.9
        
        final_yield_ha = predicted_yield_ha * rain_factor

        # 4. Results
        area_ha = area_acres * 0.4047
        total_prod_kg = final_yield_ha * area_ha * 1000
        
        price = 30
        for k, v in price_dict.items():
            if k.lower() in crop.lower():
                price = v
                break
        
        revenue = total_prod_kg * price

        return jsonify({
            'success': True,
            'production_kg': round(total_prod_kg, 2),
            'revenue_inr': round(revenue, 2),
            'yield_per_acre': round(total_prod_kg / area_acres, 2)
        })

    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 500

if __name__ == '__main__':
    # Use the PORT environment variable for Render, default to 5000
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port)

    