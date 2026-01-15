module test_undefined;
    wire data;
    wire [7:0] result;
    
    assign result = undefined_signal;  // Error: undefined_signal not declared
endmodule
