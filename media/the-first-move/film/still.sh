#!/bin/bash
# still.sh OUT : render the stills listed in OUT/plan.json as OUT/NN.png (time order)
O=$1;J=${J:-3}
one(){ n=$1;[ $n = M ] && export LIVE=1;s=$(python3 -c "import json;print(json.load(open('$O/plan.json'))['$n']['scene'])");./film $s $O/$n.txt "$O/${n}_%d.png" > $O/$n.log 2>&1;k=0;for i in $(python3 -c "import json;print(*json.load(open('$O/plan.json'))['$n']['idx'])");do mv $O/${n}_$k.png $O/$(printf %02d $i).png;k=$((k+1));done;echo "$n $(tail -1 $O/$n.log)"; }
export -f one;export O;python3 -c "import json;print('\n'.join(json.load(open('$O/plan.json'))))" | xargs -P $J -I{} bash -c 'one {}'
