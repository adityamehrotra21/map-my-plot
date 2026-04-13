from flask import Flask, render_template, request, redirect, url_for, jsonify
import pandas as pd
import numpy as np
import json
import os

app = Flask(__name__)

# ─── Load Dataset ───────────────────────────────────────────────────────────
DATA_PATH = os.path.join(os.path.dirname(__file__), 'data', 'land_prices.csv')
df = pd.read_csv(DATA_PATH)

# Historical year columns
YEAR_COLS = [
    'price_per_sqft_2020', 'price_per_sqft_2021', 'price_per_sqft_2022',
    'price_per_sqft_2023', 'price_per_sqft_2024', 'price_per_sqft_2025',
    'price_per_sqft_2026'
]
YEARS = [2020, 2021, 2022, 2023, 2024, 2025, 2026]


def predict_prices(row, future_years=5):
    """
    Use polynomial regression (degree 2) on historical prices to forecast
    future prices per sq ft for the next `future_years` years.
    """
    historical = [row[c] for c in YEAR_COLS]
    x = np.array(YEARS, dtype=float)
    y = np.array(historical, dtype=float)

    # Fit quadratic polynomial
    coeffs = np.polyfit(x, y, 2)
    poly = np.poly1d(coeffs)

    predictions = {}
    for yr in range(2027, 2027 + future_years):
        pred = max(poly(yr), y[-1] * 0.9)  # floor at 90% of current price
        predictions[yr] = round(pred)
    return predictions


def compute_cagr(start_price, end_price, years):
    """Compute Compound Annual Growth Rate."""
    if start_price <= 0:
        return 0
    return round(((end_price / start_price) ** (1 / years) - 1) * 100, 2)


def get_analysis_data():
    """Generate full analysis payload for the frontend."""
    records = []
    for _, row in df.iterrows():
        future = predict_prices(row)
        hist_prices = {str(y): row[c] for y, c in zip(YEARS, YEAR_COLS)}
        current_price = row['price_per_sqft_2026']
        price_2020 = row['price_per_sqft_2020']

        # CAGR from 2020 to 2026
        cagr_6yr = compute_cagr(price_2020, current_price, 6)

        # Projected CAGR from 2026 to 2031
        projected_cagr = compute_cagr(current_price, future[2031], 5)

        # Total investment for the listed area
        total_current = current_price * row['area_sqft']
        total_2031 = future[2031] * row['area_sqft']
        projected_profit = total_2031 - total_current

        # ROI %
        roi = round((projected_profit / total_current) * 100, 2) if total_current > 0 else 0

        records.append({
            'sector': row['sector'],
            'city': row['city'],
            'type': row['type'],
            'area_sqft': int(row['area_sqft']),
            'category': row['category'],
            'current_price_sqft': int(current_price),
            'circle_rate_per_sqm': int(row['circle_rate_per_sqm']),
            'road_width_m': int(row['road_width_m']),
            'metro_distance_km': float(row['metro_distance_km']),
            'airport_distance_km': float(row['airport_distance_km']),
            'historical_prices': hist_prices,
            'predicted_prices': {str(k): v for k, v in future.items()},
            'cagr_6yr': cagr_6yr,
            'projected_cagr_5yr': projected_cagr,
            'total_investment_current': round(total_current),
            'total_value_2031': round(total_2031),
            'projected_profit': round(projected_profit),
            'roi_percent': roi,
        })

    return records


# ─── Routes ─────────────────────────────────────────────────────────────────

@app.route('/')
def home():
    return render_template('home.html')


@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        username = request.form['username']
        password = request.form['password']

        # Dummy login check
        if username == "admin" and password == "1234":
            return redirect(url_for('dashboard'))
        else:
            return render_template('login.html', error="Invalid Credentials")

    return render_template('login.html')


@app.route('/dashboard')
def dashboard():
    return render_template('dashboard.html')


@app.route('/analysis')
def analysis():
    return render_template('analysis.html')


@app.route('/budget')
def budget():
    return render_template('budget.html')


@app.route('/map')
def map_view():
    return render_template('map.html')


# ─── API endpoints ──────────────────────────────────────────────────────────

@app.route('/api/data')
def api_data():
    """Return full analysis data as JSON."""
    data = get_analysis_data()
    return jsonify(data)


@app.route('/api/budget-filter')
def api_budget_filter():
    """Filter properties by budget and return recommendations."""
    budget = float(request.args.get('budget', 5000000))  # default ₹50 Lakhs
    prop_type = request.args.get('type', 'all')
    city = request.args.get('city', 'all')

    data = get_analysis_data()

    filtered = []
    for d in data:
        if d['total_investment_current'] > budget:
            continue
        if prop_type != 'all' and d['type'].lower() != prop_type.lower():
            continue
        if city != 'all' and d['city'].lower() != city.lower():
            continue
        filtered.append(d)

    # Sort by projected ROI (best returns first)
    filtered.sort(key=lambda x: x['roi_percent'], reverse=True)

    return jsonify({
        'budget': budget,
        'count': len(filtered),
        'results': filtered
    })


@app.route('/api/top-returns')
def api_top_returns():
    """Return top 10 sectors by projected ROI."""
    data = get_analysis_data()
    data.sort(key=lambda x: x['projected_cagr_5yr'], reverse=True)
    return jsonify(data[:10])


@app.route('/api/summary')
def api_summary():
    """Dashboard summary stats."""
    data = get_analysis_data()
    noida = [d for d in data if d['city'] == 'Noida']
    gnoida = [d for d in data if d['city'] == 'Greater Noida']

    avg_price_noida = round(np.mean([d['current_price_sqft'] for d in noida]))
    avg_price_gnoida = round(np.mean([d['current_price_sqft'] for d in gnoida]))
    avg_roi = round(np.mean([d['roi_percent'] for d in data]), 1)
    top_sector = max(data, key=lambda x: x['projected_cagr_5yr'])
    cheapest = min(data, key=lambda x: x['total_investment_current'])

    return jsonify({
        'total_sectors': len(data),
        'avg_price_noida': avg_price_noida,
        'avg_price_gnoida': avg_price_gnoida,
        'avg_roi': avg_roi,
        'top_sector': top_sector['sector'],
        'top_sector_cagr': top_sector['projected_cagr_5yr'],
        'cheapest_sector': cheapest['sector'],
        'cheapest_price': cheapest['total_investment_current'],
    })


if __name__ == '__main__':
    app.run(debug=True, port=5000)