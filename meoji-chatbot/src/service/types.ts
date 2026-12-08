export interface Context { areas?:string[]; area?:string; category?:string; exclude_category?:string; max_price?:number; indoor?:boolean; from?:string; to?:string; preferences?:string[]; use_bookmarks?:boolean }
export interface Event { id:string; title:string; category:string; area:string; venue:string; address:string; start_date:string; end_date:string; price:number|null; is_free:boolean|null; indoor:boolean|null; description:string; fee_text:string; homepage_url:string; source:string; updated_at:string }
export interface Reply { message:string; context:Context; recommendations:{event:Event;reasons:string[]}[]; total:number; as_of:string; engine:string; notice?:string }
export interface History { context:Context; version:number; exchanges:{question:string;response:Reply}[] }
export interface Status { ai_status?:'available'|'missing'|'disabled'|'unreachable'; model?:string|null; ready:boolean; event_count:number; engine:string; source:string }
export interface ChatApi { history():Promise<History>; status():Promise<Status>; send(message:string,id:string):Promise<Reply>; clear():Promise<unknown> }
