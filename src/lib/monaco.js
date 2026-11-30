import * as monaco from 'monaco-editor';
import {getWorker} from './runtime';

self.MonacoEnvironment = {...self.MonacoEnvironment, getWorker};

export default monaco;
