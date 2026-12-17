import shop,threading,json,urllib.request,http.cookiejar
from unittest.mock import patch

def test_http():
    server=shop.ThreadingHTTPServer(('127.0.0.1',0),shop.Handler)
    url='http://127.0.0.1:'+str(server.server_port)
    threading.Thread(target=server.serve_forever,daemon=True).start()
    client=urllib.request.build_opener(urllib.request.ProxyHandler({}),urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar()))
    original=shop.connect
    try:
        with patch.object(shop,'ORIGIN',url),patch.object(shop,'connect',lambda:original(':memory:')):
            assert b'Chat with us' in client.open(url,timeout=3).read()
            for msg,expected in [('Track my order','four-digit'),('1042','Delivered')]:
                req=urllib.request.Request(url+'/message',json.dumps({'message':msg}).encode(),{'Origin':url})
                assert expected in json.load(client.open(req,timeout=3))['reply']
    finally:
        server.shutdown()
        server.server_close()
