import uuid

from flask import Blueprint, request, jsonify
from app.services.message_service import MessageService
from app.utils.exceptions import handle_error
import logging
import threading
from datetime import datetime, timedelta
from app.utils.jsonUtil import toJson
from app.config.extract_config import ORIGINAL_DATA

bp = Blueprint('message', __name__, url_prefix='/v6/message')

# 获取logger，可以选择使用蓝图的名字作为logger的名字
logger = logging.getLogger(__name__)

@bp.route('/', methods=['POST'])
# @handle_error
def create():
    data = request.get_json()
    logger.info('create = %s', data)
    # 1. 先把 projectId clientId 拿出来
    client_id = data.pop('clientId', None)
    project_id = data.pop('projectId', None)
    # 2. 剩下的 data 就是要给 Message 的字段
    message_data = data
    # 3. 调用 service：第一个参数是 message_data（dict），第二个是 client_id
    message = MessageService.create(message_data,project_id, client_id)
    # 4. 返回
    res = toJson(message.__dict__)
    return jsonify(res)


def filter_fields(data, model):
    return {k: v for k, v in data.items() if k in model.__table__.columns.keys()}

@bp.route('/<int:id>', methods=['GET'])
# @handle_error
def select(id):
    logger.info('query = %s' % id)
    message = MessageService.select_by_id(id)
    res = toJson(message.__dict__)
    return jsonify(res)

@bp.route('/', methods=['GET'])
def select_by_page():
    # 获取分页参数（带默认值）
    page = request.args.get('page', 1, type=int)
    per_page = request.args.get('per_page', 10, type=int)
    sort_by = request.args.get('sort_by')
    order = request.args.get('order')
    
    # 获取查询参数（可选）
    data = {k: v for k, v in request.args.items() if k not in ['page', 'per_page', 'sort_by', 'order']}

    # 调用服务层
    paginated_data = MessageService.select_by_page(
        page=page,
        per_page=per_page,
        sort_by=sort_by,
        order=order,
        data=data
    )
    
    return jsonify(paginated_data)


@bp.route('/statistics/conversation-exclude-construction', methods=['GET'])
def statistics_conversation_exclude_construction():
    """
    统计conversation表中title字段不包含【施工方案参数提取】的数据
    只返回近一周的数据，按周几分组统计
    返回格式：数组，从今天往前推，如今天是周五，返回：[周五: 5, 周四: 3, 周三: 4, 周二: 2, 周一: 1, 周日: 0, 周六: 0]
    """
    try:
        from datetime import datetime, timedelta

        # 获取查询参数：开始时间（可选）
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')

        # 如果没提供时间参数，默认查询近一周
        if not start_date_str or not end_date_str:
            end_date = datetime.now()
            start_date = end_date - timedelta(days=6)  # 7天包含今天，所以是6天前
            start_date_str = start_date.strftime('%Y-%m-%d')
            end_date_str = end_date.strftime('%Y-%m-%d')

        logger.info(f'统计查询: 开始时间={start_date_str}, 结束时间={end_date_str}')

        # 调用MessageService进行统计
        statistics_result = MessageService.statistics_by_day_of_week(
            exclude_keyword='【施工方案参数提取】',
            start_date=start_date_str,
            end_date=end_date_str
        )

        # 创建一个字典来存储统计结果
        day_counts = {}
        if statistics_result:
            for day_data in statistics_result:
                day_name = day_data.get('day_of_week')
                count = day_data.get('count', 0)
                day_counts[day_name] = count

        # 生成从今天往前推一周的日期列表
        today = datetime.now()
        result_array = []

        # 中文星期映射
        chinese_days = ['周一', '周二', '周三', '周四', '周五', '周六', '周日']

        # 从今天往前推6天（共7天）
        for i in range(7):
            # 计算日期
            target_date = today - timedelta(days=i)
            # 获取星期几
            weekday_num = target_date.weekday()  # Python: 0=周一, 6=周日
            day_name = chinese_days[weekday_num]

            # 获取该天的统计数量
            count = day_counts.get(day_name, 0)

            # 添加到结果数组
            result_array.append({
                'date': target_date.strftime('%Y-%m-%d'),
                'day_of_week': day_name,
                'count': count
            })

        # 反转数组，让时间从早到晚（从一周前到今天）
        result_array.reverse()

        return jsonify({
            'success': True,
            'data': result_array,
            'total': sum([item['count'] for item in result_array]),
            'query_params': {
                'start_date': start_date_str,
                'end_date': end_date_str,
                'exclude_keyword': '【施工方案参数提取】'
            }
        })

    except Exception as e:
        logger.error(f'统计查询失败: {str(e)}')
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500


@bp.route('/statistics/message-cross-classification', methods=['GET'])
def statistics_message_cross_classification():
    """
    统计message表中question字段包含【施工方案参数提取】的记录
    按照question字段中跨***的内容进行分类，计算每个分类的百分比
    返回格式：[{跨类别: 百分比}, ...]
    """
    try:
        from datetime import datetime, timedelta
        import re

        # 获取查询参数
        start_date_str = request.args.get('start_date')
        end_date_str = request.args.get('end_date')

        # 如果没提供时间参数，默认查询所有数据
        if not start_date_str or not end_date_str:
            start_date_str = None
            end_date_str = None

        logger.info(f'跨分类统计查询: 开始时间={start_date_str}, 结束时间={end_date_str}')

        # 调用MessageService进行统计
        classification_result = MessageService.classify_by_cross_content_enhanced(
            keyword='【施工方案参数提取】',
            start_date=start_date_str,
            end_date=end_date_str
        )

        # 计算百分比
        total_count = sum(item['count'] for item in classification_result)
        result = []

        for item in classification_result:
            cross_type = item['cross_type']
            count = item['count']
            percentage = round((count / total_count * 100), 2) if total_count > 0 else 0

            result.append({
                'cross_type': cross_type,
                'count': count,
                'percentage': percentage,
                'percentage_str': f"{percentage}%"
            })

        # 按数量降序排序
        result.sort(key=lambda x: x['count'], reverse=True)

        return jsonify({
            'success': True,
            'data': result,
            'total': total_count,
            'summary': {item['cross_type']: item['percentage_str'] for item in result},
            'query_params': {
                'start_date': start_date_str,
                'end_date': end_date_str,
                'keyword': '【施工方案参数提取】'
            }
        })

    except Exception as e:
        logger.error(f'跨分类统计查询失败: {str(e)}')
        return jsonify({
            'success': False,
            'error': str(e)
        }), 500

@bp.route('/query_simple', methods=['GET'])
def query_simple():
    """
    简化版查询接口：只返回基本数据和占比
    """
    # 全局变量
    current_data = ORIGINAL_DATA.copy()
    last_update_date = None
    data_lock = threading.Lock()
    daily_increment_history = []  # 记录每日增量历史
    today_incremented = False  # 标记今天是否已进行增量
    try:
        # 检查并执行每日增量
        MessageService.check_and_perform_daily_increment(data_lock, current_data, last_update_date, today_incremented, daily_increment_history)

        with data_lock:
            # 计算占比
            data_with_percentage, total_value = MessageService.calculate_percentage(current_data)

            return jsonify({
                "code": 200,
                "message": "查询成功",
                "data": {
                    "date": datetime.now().strftime("%Y-%m-%d"),
                    "total_value": total_value,
                    "total_count": len(current_data),
                    "items": data_with_percentage
                }
            })

    except Exception as e:
        return jsonify({
            "code": 500,
            "message": f"查询失败: {str(e)}",
            "data": None
        }), 500