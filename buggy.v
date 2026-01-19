module buggy_test;
    wire data;
    assign result = data  // Missing semicolon - definite error
endmodule
