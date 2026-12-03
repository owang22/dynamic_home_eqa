import rosbag2_py, json, numpy as np, os, sys, glob
from rclpy.serialization import deserialize_message
from rosidl_runtime_py.utilities import get_message
OUT='/recordings/exports/audio_ds'; os.makedirs(OUT,exist_ok=True)
for B in sorted(glob.glob('/recordings/auto_2026113*/bag')+glob.glob('/recordings/auto_202612*/bag')):
    name=B.split('/')[-2]; o=f'{OUT}/{name}.npz'
    if os.path.exists(o) or not os.path.exists(B+'/metadata.yaml') or '/go2/audio' not in open(B+'/metadata.yaml').read(): continue
    r=rosbag2_py.SequentialCompressionReader()
    r.open(rosbag2_py.StorageOptions(uri=B,storage_id='sqlite3'),rosbag2_py.ConverterOptions('',''))
    types={t.name:t.type for t in r.get_all_topics_and_types()}
    want=[t for t in ['/go2/audio','/imu','/go2/cmd_log','/go2_states'] if t in types]
    r.set_filter(rosbag2_py.StorageFilter(topics=want)); M={t:get_message(types[t]) for t in want}
    aud=[];imu=[];cmd=[];st=[]
    while r.has_next():
        t,data,ts=r.read_next(); m=deserialize_message(data,M[t]); ts/=1e9
        if t=='/go2/audio': aud.append((m.time_frame/1e9,np.frombuffer(bytes(m.data),np.int16).copy()))
        elif t=='/imu': imu.append([ts,*m.accelerometer,*m.gyroscope,*m.rpy])
        elif t=='/go2_states': st.append([ts,m.body_height,*m.velocity[:3],m.mode,m.gait_type,*m.foot_position_body,*m.foot_speed_body])
        else: cmd.append(json.loads(m.data))
    if not aud: print(name,"no audio"); continue
    aud.sort(key=lambda a:a[0]); t0=aud[0][0]; x=np.zeros(int((aud[-1][0]-t0)*48000)+48000,np.int16)
    for ta,a in aud:
        k=int(round((ta-t0)*48000)); x[k:k+len(a)]=a[:len(x)-k]
    np.savez(o,t0=t0,x=x,imu=np.array(imu),state=np.array(st)); json.dump(cmd,open(o[:-4]+'_cmd.json','w'))
    print(name,len(aud),len(imu),len(st),len(cmd),flush=True)
