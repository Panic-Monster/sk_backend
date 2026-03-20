# app/services/message_service.py
from sqlalchemy.exc import SQLAlchemyError
from app.models.message import Message
from app.utils.database import paginate_query
from app.utils.exceptions import DatabaseError
# from app.extensions.db_extension import db
from owl_admin.ext import db
from app.utils.jsonUtil import toJson
from app.services.conversation_service import ConversationService
from owl_common.utils import security_util
from owl_common.utils.base import UtilException
import logging
import random
from datetime import datetime

logger = logging.getLogger(__name__)
class MessageService:
    @staticmethod
    def create(data: dict,project_id:str = None,
               client_id: str = None,
               user_name: str = None) -> Message:
        try:
            with db.session.begin():
                msg = Message(**data)
                db.session.add(msg)
                # 同一事务内同步更新会话表
                ConversationService.upsert_from_message(msg,project_id, client_id, user_name)
            return msg
        except SQLAlchemyError as e:
            # 事务已自动 rollback
            raise DatabaseError(f"[Message create] 失败: {e}") from e

    @staticmethod
    def select_by_id(id: int) -> Message:
        return Message.query.get_or_404(id)

    @staticmethod
    def update_by_id(id: int, data: dict) -> Message:
        message = Message.query.get_or_404(id)
        try:
            for k,v in data:
                if hasattr(message,k):
                    setattr(message,k,v)
            db.session.commit()
            return message
        except SQLAlchemyError as e:
            db.session.rollback()
            raise DatabaseError(str(e))

    @staticmethod
    def delete_by_id(id: int) -> None:
        message = Message.query.get_or_404(id)
        try:
            db.session.delete(message)
            db.session.commit()
        except SQLAlchemyError as e:
            db.session.rollback()
            raise DatabaseError(str(e))

    @staticmethod
    def select_by_page(page, per_page, data={}, sort_by=None, order='asc'):
        # 基础查询
        query = Message.query
        
        # 添加过滤条件
        for k,v in data.items():
            if v is not None and hasattr(Message, k):
                # query = query.filter(getattr(Message, k).like(f'%{v}%'))
                query = query.filter(getattr(Message, k) == v)
        
        # 排序处理
        
        if sort_by and isinstance(sort_by, str) and hasattr(Message, sort_by):
            sort_column = getattr(Message, sort_by, None)
            if sort_column:
                query = query.order_by(
                    sort_column.asc() if order == 'asc' else sort_column.desc()
                )
        
        # 应用分页
        pagination = query.paginate(
            page=page,
            per_page=per_page,
            error_out=False
        )
        # print(11)
        
        # 构建响应数据
        return {
            'list': [toJson(a.__dict__) for a in pagination.items],
            'total': pagination.total,
            'pages': pagination.pages,
            'page': page,
            'per_page': per_page,
            'has_next': pagination.has_next,
            'has_prev': pagination.has_prev
        }


    @staticmethod
    def statistics_by_day_of_week(exclude_keyword, start_date, end_date):
        """
        统计conversation表中排除特定关键词的数据，按周几分组
        使用MySQL的DAYOFWEEK函数
        """
        from sqlalchemy import func
        from app.models.message import Message
        from datetime import datetime

        try:
            # 将字符串日期转换为datetime对象
            start_dt = datetime.strptime(start_date, '%Y-%m-%d')
            end_dt = datetime.strptime(end_date, '%Y-%m-%d')

            # 使用MySQL的DAYOFWEEK函数
            # MySQL DAYOFWEEK()返回：1=周日，2=周一，3=周二，4=周三，5=周四，6=周五，7=周六
            day_of_week_num = func.dayofweek(Message.createdAt)

            # 查询：排除特定关键词，在时间范围内，按周几分组统计
            statistics = Message.query.filter(
                ~Message.question.like(f'%{exclude_keyword}%'),
                Message.createdAt.between(start_dt, end_dt)
            ).with_entities(
                day_of_week_num.label('day_num'),
                func.count().label('count')
            ).group_by('day_num').all()

            # 将数字星期转换为中文
            # MySQL DAYOFWEEK() 返回：1=周日，2=周一，3=周二，4=周三，5=周四，6=周五，7=周六
            day_mapping = {
                1: '周日',
                2: '周一',
                3: '周二',
                4: '周三',
                5: '周四',
                6: '周五',
                7: '周六'
            }

            result = []
            for day_num, count in statistics:
                day_name = day_mapping.get(day_num, f'未知({day_num})')
                result.append({
                    'day_of_week': day_name,
                    'day_num': day_num,
                    'count': count
                })

            return result

        except Exception as e:
            logger.error(f'统计失败: {str(e)}')
            # 如果还是失败，使用简单方法
            return MessageService.statistics_by_day_of_week_simple(exclude_keyword, start_date, end_date)

    @staticmethod
    def statistics_by_day_of_week_simple(exclude_keyword, start_date, end_date):
        """
        简单版本：先查询所有数据，然后在Python中处理
        """
        from app.models.message import Message
        from datetime import datetime

        start_dt = datetime.strptime(start_date, '%Y-%m-%d')
        end_dt = datetime.strptime(end_date, '%Y-%m-%d')

        # 查询所有数据
        conversations = Message.query.filter(
            ~Message.question.like(f'%{exclude_keyword}%'),
            Message.createdAt.between(start_dt, end_dt)
        ).all()

        # 初始化结果
        day_counts = {}

        # 映射表：Python的weekday()返回0-6，0=周一，6=周日
        day_mapping = {
            0: '周一',
            1: '周二',
            2: '周三',
            3: '周四',
            4: '周五',
            5: '周六',
            6: '周日'
        }

        for conv in conversations:
            if conv.createdAt:
                weekday_num = conv.createdAt.weekday()  # Python: 0=周一, 6=周日
                day_name = day_mapping.get(weekday_num)
                if day_name:
                    day_counts[day_name] = day_counts.get(day_name, 0) + 1

        # 转换为接口需要的格式
        result = []
        for day_name, count in day_counts.items():
            result.append({
                'day_of_week': day_name,
                'count': count
            })

        return result

    @staticmethod
    def classify_by_cross_content_enhanced(keyword, start_date=None, end_date=None):
        """
        匹配跨***格式，再根据内容关键词分类
        """
        from app.models.message import Message
        from datetime import datetime
        import re

        try:
            # 构建查询条件
            query = Message.query.filter(
                Message.question.like(f'%{keyword}%')
            )

            # 如果有时间范围，添加时间筛选
            if start_date:
                start_dt = datetime.strptime(start_date, '%Y-%m-%d')
                query = query.filter(Message.created_at >= start_dt)

            if end_date:
                end_dt = datetime.strptime(end_date, '%Y-%m-%d')
                query = query.filter(Message.created_at <= end_dt)

            # 查询所有符合条件的记录
            messages = query.all()

            # 初始化分类计数器
            classification_counts = {
                '跨输电线': 0,
                '跨铁路': 0,
                '跨高速': 0
            }

            for message in messages:
                if message.question:
                    question = message.question

                    # 首先尝试匹配"跨***"格式
                    cross_match = re.search(r'跨([^\s，。,.!！?？;；:：]+)', question)

                    if cross_match:
                        cross_content = cross_match.group(0)  # 获取完整匹配，如"跨输电线"

                        # 根据匹配内容进行分类
                        if re.search(r'输电线|输电|电力|电缆|高压|电线', cross_content):
                            classification_counts['跨输电线'] += 1
                        elif re.search(r'铁路|高铁|铁轨|轨道', cross_content):
                            classification_counts['跨铁路'] += 1
                        elif re.search(r'高速|公路|道路|马路', cross_content):
                            classification_counts['跨高速'] += 1
                        else:
                            # 如果没有明确分类，再检查整个question内容
                            if re.search(r'输电线|输电线路|电力线|电缆|高压线|电线', question):
                                classification_counts['跨输电线'] += 1
                            elif re.search(r'铁路|高铁|动车|铁轨|轨道交通|火车道', question):
                                classification_counts['跨铁路'] += 1
                            elif re.search(r'高速|公路|快速路|国道|省道|道路|马路', question):
                                classification_counts['跨高速'] += 1

                    else:
                        # 如果没有"跨***"格式，直接根据内容分类
                        if re.search(r'输电线|输电线路|电力线|电缆|高压线|电线', question):
                            classification_counts['跨输电线'] += 1
                        elif re.search(r'铁路|高铁|动车|铁轨|轨道交通|火车道', question):
                            classification_counts['跨铁路'] += 1
                        elif re.search(r'高速|公路|快速路|国道|省道|道路|马路', question):
                            classification_counts['跨高速'] += 1

            # 转换为列表格式
            result = []
            for cross_type, count in classification_counts.items():
                if count > 0:  # 只返回有数据的分类
                    result.append({
                        'cross_type': cross_type,
                        'count': count
                    })

            return result

        except Exception as e:
            logger.error(f'跨分类统计失败: {str(e)}')
            return []

    @staticmethod
    def convert_value_to_int(value):
        """将value转换为整数"""
        if isinstance(value, int):
            return value
        elif isinstance(value, str):
            # 提取字符串中的数字
            import re
            numbers = re.findall(r'\d+', value)
            if numbers:
                return int(numbers[0])
            else:
                return random.randint(10, 200)
        else:
            try:
                return int(value)
            except:
                return random.randint(10, 200)

    @staticmethod
    def check_and_perform_daily_increment(data_lock, current_data, last_update_date, today_incremented, daily_increment_history):
        """检查并执行每日增量操作"""

        today = datetime.now().date()

        # 如果今天是新的一天，重置增量标记
        if today != last_update_date:
            today_incremented = False
            last_update_date = today

        # 如果今天还没有进行增量，执行增量操作
        if not today_incremented:
            with data_lock:
                print(f"[{datetime.now()}] 执行每日增量操作...")

                # 确保所有value都是整数
                for item in current_data:
                    item['value'] = MessageService.convert_value_to_int(item['value'])

                # 随机挑选5个不同的label
                if len(current_data) >= 5:
                    selected_items = random.sample(current_data, 5)
                else:
                    selected_items = current_data.copy()

                increment_details = []
                total_increment = 0

                for item in selected_items:
                    old_value = item['value']
                    increment = random.randint(1, 10)
                    # 确保是整数相加
                    item['value'] = int(old_value) + int(increment)
                    total_increment += 1

                    increment_details.append({
                        "label": item['label'],
                        "old_value": old_value,
                        "increment": increment,
                        "new_value": item['value']
                    })

                # 按value从大到小排序
                current_data.sort(key=lambda x: x['value'], reverse=True)

                # 记录历史
                history_entry = {
                    "date": today.strftime("%Y-%m-%d"),
                    "selected_count": len(selected_items),
                    "total_increment": total_increment,
                    "selected_labels": [item['label'] for item in selected_items],
                    "increment_details": increment_details,
                    "top_5_after_increment": [
                        {"label": item['label'], "value": item['value']}
                        for item in current_data[:5]
                    ]
                }

                daily_increment_history.append(history_entry)
                # 只保留最近30天的历史记录
                if len(daily_increment_history) > 30:
                    daily_increment_history.pop(0)

                today_incremented = True

                print(f"[{datetime.now()}] 每日增量完成:")
                print(f"  选择了 {len(selected_items)} 个label进行增量")
                print(f"  共增加 {total_increment} 个value")
                print(f"  被选中的label: {[item['label'] for item in selected_items]}")

                return True, history_entry

        return False, None

    @staticmethod
    def calculate_percentage(data):
        """计算每个label的value占比"""
        total_value = sum(item['value'] for item in data)

        result = []
        for item in data:
            if total_value > 0:
                percentage = (item['value'] / total_value) * 100
            else:
                percentage = 0

            result.append({
                "label": item['label'],
                "value": item['value'],
                "percentage": round(percentage, 2),  # 保留2位小数
                "rank": data.index(item) + 1  # 排名
            })

        return result, total_value