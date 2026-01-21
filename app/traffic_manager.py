"""
Smart Traffic Management System
Flask-based API for traffic signal optimization
"""

from flask import Flask, jsonify, request
from datetime import datetime
import random
import logging
import os
import time
from prometheus_client import Counter, Histogram, Gauge, generate_latest
from werkzeug.middleware.dispatcher import DispatcherMiddleware
from prometheus_client import make_wsgi_app

app = Flask(__name__)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

REQUEST_COUNT = Counter(
    'traffic_requests_total',
    'Total traffic signal requests',
    ['method', 'endpoint', 'status']
)

REQUEST_LATENCY = Histogram(
    'traffic_request_latency_seconds',
    'Request latency in seconds',
    ['endpoint']
)

TRAFFIC_DENSITY = Gauge(
    'traffic_density',
    'Current traffic density',
    ['intersection_id']
)

SIGNAL_STATE = Gauge(
    'traffic_signal_state',
    'Current signal state (0=red, 1=yellow, 2=green)',
    ['intersection_id', 'direction']
)

app.wsgi_app = DispatcherMiddleware(app.wsgi_app, {
    '/metrics': make_wsgi_app()
})

intersections = {
    'INT-001': {
        'name': 'Main St & 1st Ave',
        'location': {'lat': 40.7128, 'lon': -74.0060},
        'current_density': 0,
        'signal_state': 'green',
        'last_update': None
    },
    'INT-002': {
        'name': 'Main St & 2nd Ave',
        'location': {'lat': 40.7138, 'lon': -74.0070},
        'current_density': 0,
        'signal_state': 'red',
        'last_update': None
    },
    'INT-003': {
        'name': 'Broadway & 1st Ave',
        'location': {'lat': 40.7148, 'lon': -74.0080},
        'current_density': 0,
        'signal_state': 'yellow',
        'last_update': None
    },
    'INT-004': {
        'name': 'Broadway & 2nd Ave',
        'location': {'lat': 40.7158, 'lon': -74.0090},
        'current_density': 0,
        'signal_state': 'green',
        'last_update': None
    }
}

def calculate_signal_timing(density):
    if density < 20:
        return {'green': 30, 'yellow': 3, 'red': 27}
    elif density < 50:
        return {'green': 45, 'yellow': 3, 'red': 42}
    elif density < 80:
        return {'green': 60, 'yellow': 3, 'red': 57}
    else:
        return {'green': 75, 'yellow': 3, 'red': 72}

def optimize_signal(intersection_id, density):
    timing = calculate_signal_timing(density)
    
    if density > 70:
        signal_state = 'green'
    elif density > 40:
        signal_state = 'yellow'
    else:
        signal_state = 'red'
    
    intersections[intersection_id].update({
        'current_density': density,
        'signal_state': signal_state,
        'last_update': datetime.utcnow().isoformat(),
        'timing': timing
    })
    
    TRAFFIC_DENSITY.labels(intersection_id=intersection_id).set(density)
    signal_value = {'red': 0, 'yellow': 1, 'green': 2}.get(signal_state, 0)
    SIGNAL_STATE.labels(intersection_id=intersection_id, direction='north').set(signal_value)
    
    return intersections[intersection_id]

@app.route('/')
def index():
    return jsonify({
        'service': 'Smart Traffic Management System',
        'version': '1.0.0',
        'status': 'running',
        'timestamp': datetime.utcnow().isoformat(),
        'endpoints': {
            'health': '/health',
            'intersections': '/api/intersections',
            'optimize': '/api/optimize',
            'metrics': '/metrics'
        }
    })

@app.route('/health')
def health():
    start_time = time.time()
    
    health_status = {
        'status': 'healthy',
        'timestamp': datetime.utcnow().isoformat(),
        'service': 'traffic-manager',
        'version': '1.0.0',
        'uptime': time.time() - start_time
    }
    
    REQUEST_COUNT.labels(method='GET', endpoint='/health', status='200').inc()
    
    return jsonify(health_status), 200

@app.route('/ready')
def ready():
    return jsonify({
        'status': 'ready',
        'timestamp': datetime.utcnow().isoformat()
    }), 200

@app.route('/api/intersections', methods=['GET'])
def get_intersections():
    start_time = time.time()
    
    try:
        result = {
            'count': len(intersections),
            'intersections': intersections,
            'timestamp': datetime.utcnow().isoformat()
        }
        
        REQUEST_COUNT.labels(method='GET', endpoint='/api/intersections', status='200').inc()
        REQUEST_LATENCY.labels(endpoint='/api/intersections').observe(time.time() - start_time)
        
        return jsonify(result), 200
    
    except Exception as e:
        logger.error(f"Error fetching intersections: {str(e)}")
        REQUEST_COUNT.labels(method='GET', endpoint='/api/intersections', status='500').inc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/intersections/<intersection_id>', methods=['GET'])
def get_intersection(intersection_id):
    start_time = time.time()
    
    try:
        if intersection_id not in intersections:
            REQUEST_COUNT.labels(method='GET', endpoint='/api/intersections/:id', status='404').inc()
            return jsonify({'error': 'Intersection not found'}), 404
        
        result = {
            'intersection_id': intersection_id,
            'data': intersections[intersection_id],
            'timestamp': datetime.utcnow().isoformat()
        }
        
        REQUEST_COUNT.labels(method='GET', endpoint='/api/intersections/:id', status='200').inc()
        REQUEST_LATENCY.labels(endpoint='/api/intersections/:id').observe(time.time() - start_time)
        
        return jsonify(result), 200
    
    except Exception as e:
        logger.error(f"Error fetching intersection {intersection_id}: {str(e)}")
        REQUEST_COUNT.labels(method='GET', endpoint='/api/intersections/:id', status='500').inc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/optimize', methods=['POST'])
def optimize():
    start_time = time.time()
    
    try:
        data = request.get_json()
        
        if not data or 'intersection_id' not in data or 'density' not in data:
            REQUEST_COUNT.labels(method='POST', endpoint='/api/optimize', status='400').inc()
            return jsonify({'error': 'Invalid request. Required: intersection_id, density'}), 400
        
        intersection_id = data['intersection_id']
        density = data['density']
        
        if intersection_id not in intersections:
            REQUEST_COUNT.labels(method='POST', endpoint='/api/optimize', status='404').inc()
            return jsonify({'error': 'Intersection not found'}), 404
        
        if not 0 <= density <= 100:
            REQUEST_COUNT.labels(method='POST', endpoint='/api/optimize', status='400').inc()
            return jsonify({'error': 'Density must be between 0 and 100'}), 400
        
        result = optimize_signal(intersection_id, density)
        
        logger.info(f"Optimized {intersection_id}: density={density}, signal={result['signal_state']}")
        
        REQUEST_COUNT.labels(method='POST', endpoint='/api/optimize', status='200').inc()
        REQUEST_LATENCY.labels(endpoint='/api/optimize').observe(time.time() - start_time)
        
        return jsonify({
            'status': 'success',
            'intersection_id': intersection_id,
            'optimization': result,
            'timestamp': datetime.utcnow().isoformat()
        }), 200
    
    except Exception as e:
        logger.error(f"Error optimizing traffic: {str(e)}")
        REQUEST_COUNT.labels(method='POST', endpoint='/api/optimize', status='500').inc()
        return jsonify({'error': str(e)}), 500

@app.route('/api/simulate', methods=['POST'])
def simulate():
    start_time = time.time()
    
    try:
        results = []
        for intersection_id in intersections.keys():
            density = random.randint(0, 100)
            result = optimize_signal(intersection_id, density)
            results.append({
                'intersection_id': intersection_id,
                'density': density,
                'signal_state': result['signal_state']
            })
        
        logger.info(f"Simulated traffic for {len(results)} intersections")
        
        REQUEST_COUNT.labels(method='POST', endpoint='/api/simulate', status='200').inc()
        REQUEST_LATENCY.labels(endpoint='/api/simulate').observe(time.time() - start_time)
        
        return jsonify({
            'status': 'success',
            'simulations': results,
            'timestamp': datetime.utcnow().isoformat()
        }), 200
    
    except Exception as e:
        logger.error(f"Error simulating traffic: {str(e)}")
        REQUEST_COUNT.labels(method='POST', endpoint='/api/simulate', status='500').inc()
        return jsonify({'error': str(e)}), 500

@app.errorhandler(404)
def not_found(error):
    REQUEST_COUNT.labels(method='GET', endpoint='unknown', status='404').inc()
    return jsonify({'error': 'Endpoint not found'}), 404

@app.errorhandler(500)
def internal_error(error):
    REQUEST_COUNT.labels(method='GET', endpoint='unknown', status='500').inc()
    return jsonify({'error': 'Internal server error'}), 500

if __name__ == '__main__':
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False)
