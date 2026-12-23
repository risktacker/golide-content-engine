import React from 'react';
import {registerRoot, Still} from 'remotion';
import {Thumb} from './Thumb';
registerRoot(() => <Still id="thumb" component={Thumb} width={1280} height={720} />);
