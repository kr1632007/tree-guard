import React, {createContext, useContext} from 'react';

export type DataMode = 'LIVE';

interface ModeContextValue {
  mode: DataMode;
  setMode: (mode: DataMode) => void;
}

const ModeContext = createContext<ModeContextValue>({
  mode: 'LIVE',
  setMode: () => {},
});

export function ModeProvider({children}: {children: React.ReactNode}) {
  return <ModeContext.Provider value={{mode: 'LIVE', setMode: () => {}}}>{children}</ModeContext.Provider>;
}

export function useDataMode() {
  return useContext(ModeContext);
}
