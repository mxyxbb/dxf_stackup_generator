import ezdxf
from ezdxf import path
from shapely.geometry import Polygon
import cadquery as cq
import os
import math

# =====================================================================
# [1] 核心处理层 (Processing Layer) 
# =====================================================================

def clean_coordinates(coords, tol=1e-4):
    """移除重复点，防止几何引擎崩溃"""
    if not coords: return []
    cleaned = [coords[0]]
    for pt in coords[1:]:
        dist = math.hypot(pt[0] - cleaned[-1][0], pt[1] - cleaned[-1][1])
        if dist > tol:
            cleaned.append(pt)
    return cleaned

def extract_layer_geometry(dxf_paths):
    """从多个 DXF 提取合并后的轮廓数据"""
    polygons = []
    for filepath in dxf_paths:
        try:
            doc = ezdxf.readfile(filepath)
            msp = doc.modelspace()
            for entity in msp.query('CIRCLE LWPOLYLINE'):
                try:
                    p = path.make_path(entity)
                    if p.is_closed:
                        vertices = list(p.flattening(distance=0.01))
                        coords = [(v.x, v.y) for v in vertices]
                        if len(coords) >= 3:
                            polygons.append({'poly': Polygon(coords), 'coords': coords})
                except: pass
        except Exception as e:
            print(f"    ❌ 无法读取: {os.path.basename(filepath)}")
    return polygons

def build_layer_solid(dxf_list, thickness, z_offset):
    """生成单层实体并移动到指定的 Z 高度"""
    polygons_data = extract_layer_geometry(dxf_list)
    if not polygons_data: return None

    # 1. 嵌套分析 (Depth Level)
    for i, item1 in enumerate(polygons_data):
        depth = 0
        for j, item2 in enumerate(polygons_data):
            if i != j and item2['poly'].buffer(1e-6).contains(item1['poly']):
                depth += 1
        item1['depth'], item1['holes'] = depth, []

    # 2. 孔洞归类
    even_layers = [p for p in polygons_data if p['depth'] % 2 == 0]
    odd_layers = [p for p in polygons_data if p['depth'] % 2 != 0]
    for odd in odd_layers:
        for even in even_layers:
            if even['depth'] == odd['depth'] - 1 and even['poly'].buffer(1e-6).contains(odd['poly']):
                even['holes'].append(odd['coords'])
                break

    # 3. 建模并位移
    combined_solids = []
    for entity in even_layers:
        outer = clean_coordinates(entity['coords'])
        if len(outer) < 3: continue
        if math.hypot(outer[0][0]-outer[-1][0], outer[0][1]-outer[-1][1]) > 1e-4: outer.append(outer[0])
        
        wp = cq.Workplane("XY").polyline(outer).close()
        for h_coords in entity['holes']:
            hole = clean_coordinates(h_coords)
            if len(hole) < 3: continue
            if math.hypot(hole[0][0]-hole[-1][0], hole[0][1]-hole[-1][1]) > 1e-4: hole.append(hole[0])
            wp = wp.polyline(hole).close()
        
        # 拉伸后进行 Z 轴平移
        solid = wp.extrude(thickness).translate((0, 0, z_offset))
        combined_solids.append(solid)
    
    return combined_solids

# =====================================================================
# [2] 叠层逻辑控制层 (Controller Layer) - 支持装配体树状分组和颜色分配
# =====================================================================

def run_stackup_pipeline(input_dir, output_file, stackup_config, thickness):
    print(f"🚀 开始叠层模型生成任务...")
    
    full_assembly = cq.Assembly(name="PCB_Stackup")
    
    for layer in stackup_config:
        name = layer["name"]
        z_move = layer["z_move"]
        files = [os.path.join(input_dir, f) for f in layer["files"]]
        # 提取颜色配置
        layer_color = layer.get("color")
        
        print(f"📦 处理层: {name} (Z位移: {z_move})")
        
        layer_solids = build_layer_solid(files, thickness, z_move)
        if layer_solids:
            layer_group = cq.Assembly(name=name)
            
            for i, s in enumerate(layer_solids):
                # ★ 核心改动：在将实体添加进子装配体时，为其赋予材质颜色
                layer_group.add(s, name=f"{name}_Solid_{i}", color=layer_color)
            
            full_assembly.add(layer_group, name=name)
        else:
            print(f"    ⚠️ 层 {name} 未生成有效几何体")

    import warnings
    with warnings.catch_warnings():
        warnings.simplefilter("ignore") 
        full_assembly.save(output_file, "STEP")
        
    print(f"\n✅ 整体叠层模型(带分组树结构与配色)已生成: {output_file}")
    

# =====================================================================
# [3] 配置区 (User Configuration)
# =====================================================================

if __name__ == "__main__":
    INPUT_DIR = "./dxf_files"
    OUTPUT_STEP = "./step_output/PCB_Stackup_Full.step"
    CU_THICKNESS = 0.1  # 铜厚 0.1mm
    
    # 自动创建输出文件夹
    if not os.path.exists(os.path.dirname(OUTPUT_STEP)):
        os.makedirs(os.path.dirname(OUTPUT_STEP))

    # 1. KiCad 配色方案字典
    copper_colors_raw = {
        "b": "rgb(77, 127, 196)",
        "f": "rgb(200, 52, 52)",
        "in1": "rgb(127, 200, 127)",
        "in10": "rgb(237, 124, 51)",
        "in11": "rgb(91, 195, 235)",
        "in12": "rgb(247, 111, 142)",
        "in13": "rgb(167, 165, 198)",
        "in14": "rgb(40, 204, 217)",
        "in15": "rgb(232, 178, 167)",
        "in16": "rgb(242, 237, 161)",
        "in17": "rgb(237, 124, 51)",
        "in18": "rgb(91, 195, 235)",
        "in19": "rgb(247, 111, 142)",
        "in2": "rgb(206, 125, 44)",
        "in20": "rgb(167, 165, 198)",
        "in21": "rgb(40, 204, 217)",
        "in22": "rgb(232, 178, 167)",
        "in23": "rgb(242, 237, 161)",
        "in24": "rgb(237, 124, 51)",
        "in25": "rgb(91, 195, 235)",
        "in26": "rgb(247, 111, 142)",
        "in27": "rgb(167, 165, 198)",
        "in28": "rgb(40, 204, 217)",
        "in29": "rgb(232, 178, 167)",
        "in3": "rgb(79, 203, 203)",
        "in30": "rgb(242, 237, 161)",
        "in4": "rgb(219, 98, 139)",
        "in5": "rgb(167, 165, 198)",
        "in6": "rgb(40, 204, 217)",
        "in7": "rgb(232, 178, 167)",
        "in8": "rgb(242, 237, 161)",
        "in9": "rgb(141, 203, 129)"
    }

    # 2. 颜色转换器：将 "rgb(r, g, b)" 转换为 CadQuery 认识的 0.0 ~ 1.0 的 Color 对象
    def parse_kicad_color(rgb_str):
        # 截取数字部分并按逗号分割
        nums_str = rgb_str.replace("rgb(", "").replace(")", "")
        r, g, b = [int(x.strip()) for x in nums_str.split(',')]
        # cq.Color 的 RGBA 取值范围为 0.0 到 1.0
        return cq.Color(r / 255.0, g / 255.0, b / 255.0)

    # 3. 按严格的高度顺序构建 STACKUP_PLAN (从顶层到底层依序加入)
    STACKUP_PLAN = []
    
    # 加入顶层 (Top)
    STACKUP_PLAN.append({
        "name": "Top_Layer",  
        "z_move": 2.6, 
        "files": ["mod_4816_LVDC_TH_R01-F_Cu.dxf", "mod_substrct_side.dxf"],
        "color": parse_kicad_color(copper_colors_raw["f"])
    })
    
    # 加入内层 1 和 2
    STACKUP_PLAN.append({
        "name": "Inner_1",    
        "z_move": 2.4, 
        "files": ["mod_4816_LVDC_TH_R01-In1_Cu.dxf", "mod_substrct_in.dxf"],
        "color": parse_kicad_color(copper_colors_raw["in1"])
    })
    STACKUP_PLAN.append({
        "name": "Inner_2",    
        "z_move": 2.2, 
        "files": ["mod_4816_LVDC_TH_R01-In2_Cu.dxf", "mod_substrct_in.dxf"],
        "color": parse_kicad_color(copper_colors_raw["in2"])
    })
    
    # 循环自动生成内层 3 到 11
    for i in range(3, 12):
        z_val = round(2.6 - i * 0.2, 1) # 步进下降 0.2
        STACKUP_PLAN.append({
            "name": f"Inner_{i}", 
            "z_move": z_val, 
            "files": [f"mod_4816_LVDC_TH_R01-In{i}_Cu.dxf", "mod_substrct_in.dxf"],
            "color": parse_kicad_color(copper_colors_raw[f"in{i}"])
        })
        
    # 加入内层 12
    STACKUP_PLAN.append({
        "name": "Inner_12",   
        "z_move": 0.2, 
        "files": ["mod_4816_LVDC_TH_R01-In12_Cu.dxf", "mod_substrct_in.dxf"],
        "color": parse_kicad_color(copper_colors_raw["in12"])
    })
    
    # 加入底层 (Bottom)
    STACKUP_PLAN.append({
        "name": "Bottom_Layer",
        "z_move": 0.0, 
        "files": ["mod_4816_LVDC_TH_R01-B_Cu.dxf", "mod_substrct_side.dxf"],
        "color": parse_kicad_color(copper_colors_raw["b"])
    })

    # 执行任务
    run_stackup_pipeline(INPUT_DIR, OUTPUT_STEP, STACKUP_PLAN, CU_THICKNESS)