declare module "*.css";
declare module "*.png" { const address: string; export default address; }
declare module "*.css?url" { const address: string; export default address; }
