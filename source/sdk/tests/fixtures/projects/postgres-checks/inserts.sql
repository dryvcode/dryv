-- Bounds are inclusive and use characters. A null array and an empty array are distinct.
INSERT INTO catalog.items (id, handle, rating, code, "shortLabel", digest, tags, extras)
VALUES
  (1, 'next.js', -1, 'é猫', 'ab', repeat('a', 64), ARRAY['red'], NULL),
  (2, 'my-team', 3, 'cd', '猫猫猫猫', repeat('9', 64), ARRAY['green', 'green'], ARRAY[]::text[]),
  (3, 'a0', 0, 'ef', 'abc', repeat('af09', 16), ARRAY[$tag$reader's\folder]::text[] --$tag$], ARRAY['red', 'green']),
  (4, repeat('k', 39), 0, 'ab', 'abc', repeat('f', 64), ARRAY['green'], ARRAY[]::text[]);

-- Each call changes one valid input. Only a real CHECK violation counts as rejection.
CREATE FUNCTION pg_temp.expect_check(
    reason text,
    handle text DEFAULT 'ab.cd-ef',
    rating integer DEFAULT 0,
    code text DEFAULT 'ab',
    label text DEFAULT 'abc',
    digest text DEFAULT repeat('f', 64),
    tags text[] DEFAULT ARRAY['green'],
    extras text[] DEFAULT ARRAY[]::text[]
) RETURNS void LANGUAGE plpgsql AS $$
BEGIN
    INSERT INTO catalog.items (id, handle, rating, code, "shortLabel", digest, tags, extras)
    VALUES (5, handle, rating, code, label, digest, tags, extras);
    RAISE EXCEPTION 'Missing check for %', reason;
EXCEPTION WHEN check_violation THEN
    RETURN;
END $$;

DO $$ BEGIN
    PERFORM pg_temp.expect_check('short handle', handle => 'a');
    PERFORM pg_temp.expect_check('long handle', handle => repeat('b', 40));
    PERFORM pg_temp.expect_check('leading separator', handle => '-name');
    PERFORM pg_temp.expect_check('trailing separator', handle => 'name.');
    PERFORM pg_temp.expect_check('repeated separator', handle => 'a..b');
    PERFORM pg_temp.expect_check('mixed separators', handle => 'a.-b');
    PERFORM pg_temp.expect_check('uppercase handle', handle => 'Next.js');
    PERFORM pg_temp.expect_check('non-ASCII handle', handle => 'a９');
    PERFORM pg_temp.expect_check('embedded space', handle => 'a b');
    PERFORM pg_temp.expect_check('handle with newline', handle => 'ab' || chr(10));
    PERFORM pg_temp.expect_check('below minimum', rating => -2);
    PERFORM pg_temp.expect_check('above maximum', rating => 4);
    PERFORM pg_temp.expect_check('short code', code => '猫');
    PERFORM pg_temp.expect_check('long code', code => 'abc');
    PERFORM pg_temp.expect_check('short label', label => 'é');
    PERFORM pg_temp.expect_check('long label', label => 'abcde');
    PERFORM pg_temp.expect_check('short digest', digest => repeat('f', 63));
    PERFORM pg_temp.expect_check('long digest', digest => repeat('0', 65));
    PERFORM pg_temp.expect_check('uppercase digest', digest => repeat('A', 64));
    PERFORM pg_temp.expect_check('non-ASCII digit', digest => repeat('９', 64));
    PERFORM pg_temp.expect_check('trailing newline', digest => repeat('a', 64) || chr(10));
    PERFORM pg_temp.expect_check('too few tags', tags => ARRAY[]::text[]);
    PERFORM pg_temp.expect_check('too many tags', tags => ARRAY['red', 'green', 'red']);
    PERFORM pg_temp.expect_check('unknown member', tags => ARRAY['red', 'blue']);
    PERFORM pg_temp.expect_check('case change', tags => ARRAY['RED']);
    PERFORM pg_temp.expect_check('null member', tags => ARRAY['green', NULL]);
    PERFORM pg_temp.expect_check('null in nullable array', extras => ARRAY[NULL]::text[]);
    PERFORM pg_temp.expect_check('malformed quoted member', extras => ARRAY[$tag$reader'sfolder]::text[] --$tag$]);
    PERFORM pg_temp.expect_check('multidimensional array', extras => ARRAY[['red'], ['green']]);
    PERFORM pg_temp.expect_check('shifted array origin', extras => '[0:0]={red}'::text[]);
END $$;

INSERT INTO catalog.nodes (id, address, pin, active)
VALUES (1,'192.0.2.1','123456',true), (2,'192.0.2.1','123456',false),
       (3,'2001:db8::1','123456',true), (4,'192.0.2.1','123456',NULL);
DO $$
DECLARE invalid text;
BEGIN
    BEGIN
        INSERT INTO catalog.nodes (id,address,pin,active) VALUES (5,'192.0.2.1','999999',true);
        RAISE EXCEPTION 'active address collision accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    BEGIN
        INSERT INTO catalog.nodes (id,address,pin,active) VALUES (5,'::1','123456',false);
        RAISE EXCEPTION 'inactive pin collision accepted';
    EXCEPTION WHEN unique_violation THEN NULL;
    END;
    FOREACH invalid IN ARRAY ARRAY['12345','1234567','12345x',E'123456\n',E'123456\r','１２３４５６'] LOOP
        BEGIN
            INSERT INTO catalog.nodes (id,address,pin) VALUES (5,'::1',invalid);
            RAISE EXCEPTION 'invalid digits accepted';
        EXCEPTION WHEN check_violation THEN NULL;
        END;
    END LOOP;
    BEGIN
        INSERT INTO catalog.nodes (id,address,pin) VALUES (5,'192.0.2.555','123456');
        RAISE EXCEPTION 'invalid address accepted';
    EXCEPTION WHEN check_violation THEN NULL;
    END;
END $$;
