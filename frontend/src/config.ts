export interface ChainConfig {
  id: number;
  name: string;
  shortName: string;
  nativeSymbol: string;
  nativeName: string;
  explorerUrl: string;
  feeModel: "eip1559" | "legacy";
  opStack: boolean;
  testnet: boolean;
}

export interface AppConfig {
  rpcUrl: string;
  csrfToken: string;
  vaultNamespace: string;
  chains: ChainConfig[];
  providerConfigured: boolean;
  reownProjectId: string;
  canBroadcast: boolean;
  kycUrl: string;
  appName: string;
}

export function loadConfig(doc: Document = document): AppConfig {
  const element = doc.getElementById("web3-config");
  if (!element?.textContent) throw new Error("Wallet configuration is missing from the page.");
  const config = JSON.parse(element.textContent) as AppConfig;
  if (!config.rpcUrl || !config.vaultNamespace || !Array.isArray(config.chains) || config.chains.length === 0) {
    throw new Error("Wallet configuration is incomplete.");
  }
  return config;
}
