"""Check the starter notebook, Python helper and redaction boundaries offline."""
import json
from pathlib import Path
from types import SimpleNamespace,ModuleType
import sys
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from nietzsche_monitor import TrainingMonitor

def check():
    trainer=TrainingMonitor('Run')
    for args in [{'accuracy':80},{'loss':float('nan')},{'weights':'anything'},
                 {'checkpoint':'/secret/path'},{'status':'unknown'},{'step':0.2}]:
        try:trainer.log(**args)
        except ValueError:pass
        else:raise AssertionError('Invalid sample accepted')
    assert not trainer.snapshot()['history']
    for step in range(500):trainer.log(epoch=step//10,step=step,loss=1/(1+step))
    trainer.log(checkpoint='E49',status='saving')
    trainer.finish()
    data=trainer.snapshot()
    assert len(data['history'])==120
    assert data['history'][-1]['checkpoint']=='E49' and data['history'][-1]['status']=='completed'
    assert data['history'][-1]['step']==499
    assert 'loss' not in data['history'][-1]
    notebook=json.loads((ROOT/'Training_Monitor_Colab.ipynb').read_text())
    code=[''.join(c['source']) for c in notebook['cells'] if c['cell_type']=='code']
    assert (ROOT/'nietzsche_monitor.py').read_text().split('if __name__ == "__main__":')[0].strip() in code[0]
    api=ModuleType('google.colab')
    api.output=SimpleNamespace(serve_kernel_port_as_iframe=lambda port,**opts:None)
    scope={}
    with patch.dict(sys.modules,{'google.colab':api}),patch('time.sleep',return_value=None):
        for cell in code:exec(compile(cell,'starter','exec'),scope)
    history=scope['monitor'].snapshot()['history']
    assert history[-1]['epoch']==45 and history[-1]['status']=='completed'
    assert history[0]['loss']>history[-2]['loss'] and scope['monitor']._http is None
    print('Python validation and starter notebook training loop passed with simulated Colab output.')
if __name__=='__main__':check()
