from flask import jsonify

def success_response(data=None, status_code=200):
    """成功响应格式"""
    response = {
        'success': True,
        'data': data
    }
    return jsonify(response), status_code

def error_response(message, status_code):
    """错误响应格式"""
    response = {
        'success': False,
        'error': {
            'code': status_code,
            'message': message
        }
    }
    return jsonify(response), status_code