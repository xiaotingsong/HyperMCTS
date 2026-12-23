PROVINCE_ALIASES = {
    'beijing': ['beijing', 'bj', '北京'],
    'shanghai': ['shanghai', 'sh', '上海'],
    'tianjin': ['tianjin', 'tj', '天津'],
    'chongqing': ['chongqing', 'cq', '重庆'],
    'hebei': ['hebei', 'ji', '河北'],
    'shanxi': ['shanxi', 'jin', '山西'],
    'liaoning': ['liaoning', 'liao', '辽宁'],
    'jilin': ['jilin', 'ji_ln', '吉林'],
    'heilongjiang': ['heilongjiang', 'hei', '黑龙江'],
    'jiangsu': ['jiangsu', 'su', '江苏'],
    'zhejiang': ['zhejiang', 'zhe', '浙江'],
    'anhui': ['anhui', 'wan', '安徽'],
    'fujian': ['fujian', 'min', '福建'],
    'jiangxi': ['jiangxi', 'gan', '江西'],
    'shandong': ['shandong', 'lu', '山东'],
    'henan': ['henan', 'yu', '河南'],
    'hubei': ['hubei', 'e', '湖北'],
    'hunan': ['hunan', 'xiang', '湖南'],
    'guangdong': ['guangdong', 'yue', 'gd', '广东'],
    'hainan': ['hainan', 'qiong', '海南'],
    'sichuan': ['sichuan', 'chuan', 'shu', '四川'],
    'guizhou': ['guizhou', 'qian', 'gui_gz', '贵州'],
    'yunnan': ['yunnan', 'yun', 'dian', '云南'],
    'shaanxi': ['shaanxi', 'shan', 'qin', '陕西'],
    'gansu': ['gansu', 'gan_gs', '甘肃'],
    'qinghai': ['qinghai', 'qing', '青海'],
    'inner mongolia': ['inner mongolia', 'neimenggu', 'meng', '内蒙古'],
    'guangxi': ['guangxi', 'gui', '广西'],
    'tibet': ['tibet', 'xizang', 'zang', '西藏'],
    'ningxia': ['ningxia', 'ning', '宁夏'],
    'xinjiang': ['xinjiang', 'xin', '新疆'],
    'hongkong': ['hongkong', 'hk', 'xianggang', '香港'],
    'macau': ['macau', 'mo', 'aomen', '澳门'],
    'taiwan': ['taiwan', 'tw', '台湾']
}

PROVINCE_NORMALIZATION_MAP = {
    alias: std_name for std_name, aliases in PROVINCE_ALIASES.items() for alias in aliases
}

REGION_MAP = {
    'beijing': 'NC', 'tianjin': 'NC', 'hebei': 'NC', 'shanxi': 'NC', 'inner mongolia': 'NC',
    'liaoning': 'NE', 'jilin': 'NE', 'heilongjiang': 'NE',
    'shanghai': 'EC', 'jiangsu': 'EC', 'zhejiang': 'EC', 'anhui': 'EC', 'fujian': 'EC', 'jiangxi': 'EC', 'shandong': 'EC',
    'henan': 'CC', 'hubei': 'CC', 'hunan': 'CC',
    'guangdong': 'SC', 'guangxi': 'SC', 'hainan': 'SC', 'hongkong': 'SC', 'macau': 'SC', 'taiwan': 'SC',
    'sichuan': 'SW', 'chongqing': 'SW', 'guizhou': 'SW', 'yunnan': 'SW', 'tibet': 'SW',
    'shaanxi': 'NW', 'gansu': 'NW', 'qinghai': 'NW', 'ningxia': 'NW', 'xinjiang': 'NW',
}

BASE_REGION_TIME = {
    'NC': {'NC': 1, 'NE': 2, 'EC': 2, 'CC': 2, 'SC': 3, 'SW': 3, 'NW': 3},
    'NE': {'NC': 2, 'NE': 1, 'EC': 3, 'CC': 3, 'SC': 4, 'SW': 4, 'NW': 4},
    'EC': {'NC': 2, 'NE': 3, 'EC': 1, 'CC': 2, 'SC': 2, 'SW': 3, 'NW': 4},
    'CC': {'NC': 2, 'NE': 3, 'EC': 2, 'CC': 1, 'SC': 2, 'SW': 2, 'NW': 3},
    'SC': {'NC': 3, 'NE': 4, 'EC': 2, 'CC': 2, 'SC': 1, 'SW': 3, 'NW': 4},
    'SW': {'NC': 3, 'NE': 4, 'EC': 3, 'CC': 2, 'SC': 3, 'SW': 1, 'NW': 3},
    'NW': {'NC': 3, 'NE': 4, 'EC': 4, 'CC': 3, 'SC': 4, 'SW': 3, 'NW': 1},
}

PROVIDER_MODIFIERS = {
    'sf express': -2, 'sf': -2,
    'jd logistics': -1, 'jd': -1,
    'yto express': 1, 'yto': 0,
    'zto express': 1, 'zto': 0,
    'sto express': 1, 'sto': 0,
    'yunda express': 1, 'yunda': 0,
    'cainiao': 1,
    'china post': 2,
    'ems': 0,
    'deppon express': 0, 'deppon': 0,
    'default': 0
}


def province(address: str) -> str:
    text = address.lower().replace(' ', '').replace('province', '').replace('city', '')
    for alias in sorted(PROVINCE_NORMALIZATION_MAP, key=len, reverse=True):
        if alias.replace(' ', '') in text and (len(alias) > 2 or alias == text or not alias.isascii()):
            return PROVINCE_NORMALIZATION_MAP[alias]
    raise ValueError('A valid province name is required')


def calculate_transport_time(product: dict, destination_address: str, provider: str = '') -> dict:
    shipping = product.get('shipping_info', {})
    origin = shipping.get('origin', '')
    origin_province = province(origin)
    destination_province = province(destination_address)
    provider = (provider or shipping.get('provider', 'default')).lower().replace('_', ' ')
    days = BASE_REGION_TIME[REGION_MAP[origin_province]][REGION_MAP[destination_province]]
    remote = {'tibet', 'xinjiang', 'qinghai', 'inner mongolia'}
    if origin_province in remote or destination_province in remote:
        days += 2
    return {
        'product_id': product['product_id'],
        'origin': origin,
        'destination': destination_address,
        'estimated_delivery_days': max(1, days + PROVIDER_MODIFIERS.get(provider, 0)),
    }
